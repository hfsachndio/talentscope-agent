"""Hybrid candidate-pool search: pgvector cosine + Postgres full-text, fused with RRF."""
from __future__ import annotations

from .. import db
from . import embeddings

SQL = """
with q as (select %(vec)s::extensions.vector as v, websearch_to_tsquery('english', %(text)s::text) as t),
vec as (
  select c.id, row_number() over (order by c.embedding operator(extensions.<=>) q.v) as r
    from public.candidate_chunks c, q
   where c.job_id = %(job)s::uuid and c.owner_id = %(owner)s::uuid and q.v is not null and c.embedding is not null
   order by c.embedding operator(extensions.<=>) q.v limit 40),
kw as (
  select c.id, row_number() over (order by ts_rank_cd(c.tsv, q.t) desc) as r
    from public.candidate_chunks c, q
   where c.job_id = %(job)s::uuid and c.owner_id = %(owner)s::uuid and c.tsv @@ q.t
   order by ts_rank_cd(c.tsv, q.t) desc limit 40),
fused as (
  select id, sum(1.0 / (60 + r)) as score from (select * from vec union all select * from kw) u group by id)
select ch.candidate_id, cand.display_name, cand.score as candidate_score, cand.stage,
       ch.content, f.score
  from fused f
  join public.candidate_chunks ch on ch.id = f.id
  join public.candidates cand on cand.id = ch.candidate_id
 order by f.score desc
 limit %(k)s::int
"""


async def search(owner_id: str, job_id: str, query: str, k: int = 8) -> list[dict]:
    [vec] = await embeddings.embed_or_none([query], task="RETRIEVAL_QUERY")
    rows = await db.fetch_named(SQL, {"vec": embeddings.to_pgvector(vec) if vec else None, "text": query, "job": job_id,
                                      "owner": owner_id, "k": k * 2})
    seen: set[str] = set()
    out = []
    for r in rows:
        cid = str(r["candidate_id"])
        if cid in seen:
            continue
        seen.add(cid)
        out.append({"candidate_id": cid, "name": r["display_name"], "stage": r["stage"],
                    "screen_score": float(r["candidate_score"]) if r["candidate_score"] is not None else None,
                    "excerpt": r["content"][:600], "relevance": round(float(r["score"]), 4)})
        if len(out) >= k:
            break
    return out
