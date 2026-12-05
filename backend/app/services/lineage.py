from collections import defaultdict, deque
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models.audits import Audit
from app.db.models.claims import Claim, Relation
from app.db.models.documents import Document, DocumentVersion, Evidence, now
from app.db.models.lineage import ClaimDependency, ClaimImpact, EvidenceChange
from app.db.models.reports import AuditRun, Generation
from app.engines.changes import compare_evidence
from app.parsers import parse_file
from app.schemas.lineage import ChangeResponse, GraphEdge, GraphNode, GraphResponse, ImpactResponse
from app.services.claims import claim_relations
from app.services.documents import build_evidence, evidence_response


class MissingRecord(ValueError):
    pass


class VersionConflict(ValueError):
    pass


def require_document_record(session, document_id):
    document = session.get(Document, document_id)
    if document is None:
        raise MissingRecord("Document not found")
    return document


def version_query(document_id, number):
    return select(DocumentVersion).where(
        DocumentVersion.document_id == document_id, DocumentVersion.version_number == number
    )


def list_versions(session, document_id):
    return list(
        session.scalars(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number.desc())
        )
    )


def incoming_history(session, document_id, ids):
    """Preserve dependency continuity when identical fragments move between versions."""
    aliases = set(ids)
    queue = deque(ids)
    previous = dict(
        session.execute(
            select(EvidenceChange.after_id, EvidenceChange.before_id)
            .join(DocumentVersion, EvidenceChange.version_id == DocumentVersion.id)
            .where(DocumentVersion.document_id == document_id, EvidenceChange.kind == "unchanged")
        ).all()
    )
    while queue:
        older = previous.get(queue.popleft())
        if older is not None and older not in aliases:
            aliases.add(older)
            queue.append(older)
    return aliases


def outgoing_dependencies(session):
    edges = defaultdict(list)
    for edge in session.scalars(select(ClaimDependency)):
        edges[edge.upstream_id].append(edge)
    return edges


def dependency_impacts(session, document_id, changes):
    changed = {before for kind, before, _ in changes if kind in {"modified", "deleted"}}
    if not changed:
        return {}
    aliases = incoming_history(session, document_id, changed)
    evidence_by_claim = defaultdict(set)
    alias_ids = sorted(aliases)
    for start in range(0, len(alias_ids), 900):
        chunk = alias_ids[start : start + 900]
        for claim_id, evidence_id in session.execute(
            select(Relation.source_node_id, Relation.target_node_id).where(
                Relation.target_node_id.in_(chunk)
            )
        ):
            evidence_by_claim[claim_id].add(evidence_id)
    latest = select(
        Audit.claim_id,
        Audit.evidence_ids_json,
        func.row_number()
        .over(partition_by=Audit.claim_id, order_by=(Audit.reviewed_at.desc(), Audit.id.desc()))
        .label("rank"),
    ).subquery()
    for claim_id, evidence_ids in session.execute(
        select(latest.c.claim_id, latest.c.evidence_ids_json).where(latest.c.rank == 1)
    ):
        hits = aliases.intersection(evidence_ids)
        if hits:
            evidence_by_claim[claim_id].update(hits)
    edges = outgoing_dependencies(session)
    visited = set(evidence_by_claim)
    upstream = defaultdict(set)
    queue = deque(sorted(visited))
    while queue:
        node = queue.popleft()
        for edge in edges[node]:
            child = edge.downstream_id
            upstream[child].add(node)
            if child not in visited:
                visited.add(child)
                queue.append(child)
    return {id_: (sorted(evidence_by_claim[id_]), sorted(upstream[id_])) for id_ in sorted(visited)}


def impact_rows(session, document_id, version_id=None):
    query = (
        select(ClaimImpact, Claim, DocumentVersion.version_number)
        .join(Claim, ClaimImpact.claim_id == Claim.id)
        .join(DocumentVersion, ClaimImpact.version_id == DocumentVersion.id)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc(), ClaimImpact.claim_id)
    )
    if version_id is not None:
        query = query.where(ClaimImpact.version_id == version_id)
    return [
        ImpactResponse(
            version_number=number,
            claim=claim,
            evidence_ids=row.evidence_ids,
            upstream_ids=row.upstream_ids,
        )
        for row, claim, number in session.execute(query)
    ]


def change_rows(changes, before, after, previous_number, next_number):
    old = {item.id: item for item in before}
    new = {item.id: item for item in after}
    return [
        ChangeResponse(
            kind=kind,
            before=evidence_response(old[old_id], previous_number) if old_id else None,
            after=evidence_response(new[new_id], next_number) if new_id else None,
        )
        for kind, old_id, new_id in changes
        if kind != "unchanged"
    ]


def evidence_for_version(session, version_id):
    return list(
        session.scalars(
            select(Evidence).where(Evidence.version_id == version_id).order_by(Evidence.position)
        )
    )


def describe_version(session, document_id, number):
    version = session.scalar(version_query(document_id, number))
    if version is None:
        raise MissingRecord("Version not found")
    previous = session.scalar(version_query(document_id, number - 1))
    changes = [
        (item.kind, item.before_id, item.after_id)
        for item in session.scalars(
            select(EvidenceChange).where(
                EvidenceChange.version_id == version.id, EvidenceChange.kind != "unchanged"
            )
        )
    ]
    rows = []
    if previous is not None:
        rows = change_rows(
            changes,
            evidence_for_version(session, previous.id),
            evidence_for_version(session, version.id),
            number - 1,
            number,
        )
    return {
        "version": version,
        "changes": rows,
        "affected": impact_rows(session, document_id, version.id),
    }


def process_version(engine, directory, document_id, file_type, data, summary, *, preview=False):
    digest = sha256(data).hexdigest()
    with Session(engine, expire_on_commit=False) as session:
        document = require_document_record(session, document_id)
        if document.file_type != file_type:
            raise VersionConflict("New version must use the same file format")
        session.rollback()
        fragments = parse_file(file_type, data)
        session.execute(text("BEGIN" if preview else "BEGIN IMMEDIATE"))
        document = require_document_record(session, document_id)
        current = session.scalar(version_query(document_id, document.current_version))
        if current.content_hash == digest:
            return {"version": current, "identical": True, "changes": [], "affected": []}
        if not preview and session.scalar(
            select(Document.id).where(
                Document.id != document_id,
                Document.file_type == file_type,
                Document.content_hash == digest,
            )
        ):
            raise VersionConflict("Another material already has this content")
        next_number = current.version_number + 1
        version_id = uuid4().hex
        relative = f"originals/{version_id}.{file_type}"
        before = evidence_for_version(session, current.id)
        after = build_evidence(document_id, version_id, fragments)
        changes = compare_evidence(before, after)
        affected = dependency_impacts(session, document_id, changes)
        version = DocumentVersion(
            id=version_id,
            document_id=document_id,
            version_number=next_number,
            content_hash=digest,
            storage_path=relative,
            change_summary=summary,
            created_at=now(),
        )
        impact = []
        for claim_id, (evidence_ids, upstream_ids) in affected.items():
            claim = session.get(Claim, claim_id)
            impact.append(
                ImpactResponse(
                    version_number=next_number,
                    claim=claim,
                    evidence_ids=evidence_ids,
                    upstream_ids=upstream_ids,
                )
            )
        if not preview:
            original = directory / relative
            created = False
            try:
                with original.open("xb") as stream:
                    created = True
                    stream.write(data)
                document.content_hash = digest
                document.storage_path = relative
                document.current_version = next_number
                document.updated_at = now()
                session.add(version)
                session.flush()
                session.add_all(after)
                session.flush()
                session.add_all(
                    EvidenceChange(
                        id=uuid4().hex,
                        version_id=version_id,
                        before_id=old,
                        after_id=new,
                        kind=kind,
                    )
                    for kind, old, new in changes
                )
                for entry in impact:
                    claim = session.get(Claim, entry.claim.id)
                    claim.verification_status = "needs_reaudit"
                    claim.updated_at = now()
                    session.add(
                        ClaimImpact(
                            id=uuid4().hex,
                            claim_id=claim.id,
                            version_id=version_id,
                            evidence_ids=entry.evidence_ids,
                            upstream_ids=entry.upstream_ids,
                        )
                    )
                    entry.claim.verification_status = "needs_reaudit"
                    entry.claim.updated_at = claim.updated_at
                session.commit()
            except Exception:
                session.rollback()
                if created:
                    original.unlink(missing_ok=True)
                raise
        return {
            "version": version,
            "changes": change_rows(changes, before, after, current.version_number, next_number),
            "affected": impact,
        }


def add_dependency(engine, downstream, upstream, rationale):
    with Session(engine, expire_on_commit=False) as session, session.begin():
        session.execute(text("BEGIN IMMEDIATE"))
        child = session.get(Claim, downstream)
        parent = session.get(Claim, upstream)
        if parent is None or child is None:
            raise MissingRecord("Claim not found")
        edges = outgoing_dependencies(session)
        for edge in edges[upstream]:
            if edge.downstream_id == downstream:
                return edge
        pending = [downstream]
        visited = set()
        while pending:
            node = pending.pop()
            if node == upstream:
                raise VersionConflict("Claim dependency would create a cycle")
            if node not in visited:
                visited.add(node)
                pending.extend(edge.downstream_id for edge in edges[node])
        edge = ClaimDependency(
            id=uuid4().hex, upstream_id=upstream, downstream_id=downstream, rationale=rationale
        )
        session.add(edge)
        if parent.verification_status == "needs_reaudit":
            # A dependency added after a change inherits the unresolved impacts.
            visited.add(downstream)
            open_impacts = session.scalars(
                select(ClaimImpact).where(ClaimImpact.claim_id == upstream)
            ).all()
            for node in sorted(visited):
                item = session.get(Claim, node)
                item.verification_status = "needs_reaudit"
                item.updated_at = now()
                for version_id in {impact.version_id for impact in open_impacts}:
                    old = session.scalar(
                        select(ClaimImpact).where(
                            ClaimImpact.claim_id == node, ClaimImpact.version_id == version_id
                        )
                    )
                    if old is None:
                        session.add(
                            ClaimImpact(
                                id=uuid4().hex,
                                version_id=version_id,
                                claim_id=node,
                                evidence_ids=[],
                                upstream_ids=[upstream],
                            )
                        )
        return edge


def graph_for_claim(session, claim_id):
    if session.get(Claim, claim_id) is None:
        raise MissingRecord("Claim not found")
    nodes, edges = {}, {}
    reports = set(session.scalars(select(Generation.report_id).union(select(AuditRun.report_id))))
    dependencies = session.scalars(select(ClaimDependency)).all()
    by_claim = defaultdict(list)
    for edge in dependencies:
        by_claim[edge.upstream_id].append(edge)
        by_claim[edge.downstream_id].append(edge)
    queue = deque([claim_id])
    visited = set()
    while queue:
        id_ = queue.popleft()
        if id_ in visited:
            continue
        visited.add(id_)
        claim = session.get(Claim, id_)
        claim_node = f"claim:{id_}"
        nodes[claim_node] = GraphNode(
            id=claim_node,
            kind="claim",
            label=claim.text,
            claim=claim,
            report_available=claim.report_id in reports,
        )
        for dependency in by_claim[id_]:
            edges[dependency.id] = GraphEdge(
                id=dependency.id,
                source=f"claim:{dependency.upstream_id}",
                target=f"claim:{dependency.downstream_id}",
                relation="DERIVED_FROM",
                rationale=dependency.rationale,
            )
            queue.extend((dependency.upstream_id, dependency.downstream_id))
        for link in claim_relations(session, id_):
            item = link.evidence
            source = f"evidence:{item.evidence_id}"
            document = session.get(Document, item.document_id)
            nodes[source] = GraphNode(
                id=source,
                kind="evidence",
                label=item.content[:120],
                evidence=item,
                filename=document.filename,
            )
            edges[link.id] = GraphEdge(
                id=link.id,
                source=source,
                target=claim_node,
                relation=link.relation_type,
                rationale=claim.source_rationale,
            )
        audit = session.scalar(
            select(Audit)
            .where(Audit.claim_id == id_)
            .order_by(Audit.reviewed_at.desc(), Audit.id.desc())
            .limit(1)
        )
        if audit is not None:
            for index, citation in enumerate(audit.citations_json):
                item = citation["evidence"]
                source = f"evidence:{item['evidence_id']}"
                document = session.get(Document, item["document_id"])
                nodes[source] = GraphNode(
                    id=source,
                    kind="evidence",
                    label=item["content"][:120],
                    evidence=item,
                    filename=document.filename,
                )
                edge_id = f"{audit.id}:{index}"
                relation = {
                    "supported": "DIRECTLY_SUPPORTS",
                    "partially_supported": "PARTIALLY_SUPPORTS",
                    "contradicted": "CONTRADICTS",
                }.get(audit.verification_status, "CITED_IN_AUDIT")
                if audit.verification_status == "contradicted" and len(audit.evidence_ids_json) > 1:
                    relation = "CITED_IN_AUDIT"
                edges[edge_id] = GraphEdge(
                    id=edge_id,
                    source=source,
                    target=claim_node,
                    relation=relation,
                    rationale=audit.reason,
                )
    return GraphResponse(nodes=list(nodes.values()), edges=list(edges.values()))
