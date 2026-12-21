#!/usr/bin/env python3
"""Build the starting state of the case registers from the project GEDCOM.

One-off importer: GEDCOM stays the source of truth for the tree; the case
registers re-express the same evidence in the skill's artifact → claim →
relationship model. Run from anywhere:

    python3 -I research/case-vinogradova/tools/import_gedcom.py

Automatic part: every unique citation (@S@ + PAGE) becomes an artifact,
every INDI a person, every FAM edge a relationship. Direct-line edges and
facts are overridden by the hand-reviewed table in curation.py.
"""

from __future__ import annotations

import csv
import hashlib
import re
import sys
from collections import defaultdict
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

from gedlib import Node, parse  # noqa: E402
from sources import MEDIA, ORAL, S  # noqa: E402

CASE = TOOLS.parent
REPO = CASE.parent.parent
GED = REPO / "public" / "fedorovka_family.ged"
LOG = REPO / "docs" / "indexing-log.md"
IMPORT_DATE = "2026-10-25"

FACT_TAGS = ["BIRT", "CHR", "MARR", "DEAT", "BURI", "RESI", "EVEN", "OCCU", "RELI"]
URL = re.compile(r"https?://\S+")
ARCH = re.compile(r"(ф\.\s*[\wА-Яа-я-]+,?\s*оп\.\s*[\w-]+,?\s*д\.\s*[\w-]+[^—;]*)")


def pid(xref: str) -> str:
    return "P-%04d" % int(xref.strip("@I"))


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in header})


def header_of(name: str) -> list[str]:
    with (CASE / name).open(encoding="utf-8") as handle:
        return next(csv.reader(handle))


# ---------------------------------------------------------------- GEDCOM model

recs = parse(GED)
INDI = {k: v for k, v in recs.items() if v.tag == "INDI"}
FAM = {k: v for k, v in recs.items() if v.tag == "FAM"}
SOUR = {k: v for k, v in recs.items() if v.tag == "SOUR"}


def ancestors(root: str = "@I1@") -> dict[str, int]:
    gen, queue = {}, [(root, 0)]
    while queue:
        xref, g = queue.pop(0)
        if xref in gen:
            continue
        gen[xref] = g
        for famc in INDI[xref].all("FAMC"):
            fam = FAM[famc.value]
            for role in ("HUSB", "WIFE"):
                if fam.val(role):
                    queue.append((fam.val(role), g + 1))
    return gen


DIRECT = ancestors()


def members(fam: Node) -> list[str]:
    out = [fam.val(r) for r in ("HUSB", "WIFE") if fam.val(r)]
    return out + [c.value for c in fam.all("CHIL")]


# ------------------------------------------------------------- independence

def village(sid: str, page: str, owners: list[str]) -> str:
    if "Кузьминовк" in page or "kuzminovka" in page or "л.647" in page:
        return "Кузьминовка"
    names = " ".join(INDI[o].val("NAME") for o in owners if o in INDI)
    if sid in ("S1", "S2", "S6") and "Антошкин" in names:
        return "Кузьминовка"
    return "Фёдоровка"


YEAR_OF = {"S1": "1834", "S2": "1850", "S5": "1811", "S6": "1816-1820", "S3": "1795"}


def independence_group(sid: str, page: str, owners: list[str]) -> str:
    """Group copies/indexes of one underlying record together."""
    import curation
    for (osid, needle), group in curation.GROUP_OVERRIDES.items():
        if osid == sid and needle in page:
            return group
    if sid in curation.FAMILY_CHAIN:
        return "IG-oral-family"
    if not page.strip():
        return f"IG-{sid}"
    if sid in ("S32", "S80", "S81"):
        return "IG-familio-trees"
    if sid in ("S28", "S36"):
        return "IG-research-tables-1850"
    if sid == "S21":
        return "IG-bekin-manuscript"
    if sid in YEAR_OF or sid == "S33":
        year = YEAR_OF.get(sid)
        if sid == "S33":
            m = re.search(r"РС (\d{4})", page)
            year = m[1] if m else "1850"
        yard = re.search(r"двор[а]? ?№?\s*(\d+)", page)
        return f"IG-RS{year}-{village(sid, page, owners)}-двор{yard[1] if yard else '?'}"
    if sid == "S18":
        return "IG-RS1811-Молчаново-двор-Антона"
    if sid in ("S7", "S8", "S9", "S10", "S11", "S13", "S66", "S40", "S41", "S42", "S43"):
        rec = re.search(r"запис[ьи] (?:о браке )?№\s*(\d+)\s*(м\.п\.|ж\.п\.|женского|мужского)?", page)
        kind = (rec[2] or "")[:1] if rec else ""
        return f"IG-{sid}-№{rec[1]}{kind}" if rec else f"IG-{sid}-{page[:40]}"
    if sid in ("S12", "S24", "S25", "S72"):
        row = re.search(r"строк[аи] (\d+)", page)
        return f"IG-{sid}-строка{row[1]}" if row else f"IG-{sid}-{page[:40]}"
    if sid in ("S14", "S15", "S16", "S17", "S37"):
        yard = re.search(r"двор (\d+)|строка №(\d+)", page)
        return f"IG-{sid}-{(yard[1] or yard[2]) if yard else page[:40]}"
    if sid in ("S31", "S34", "S35"):
        if "/warunit/" in page or "/ops/" in page or "/memorial/burial/" in page:
            return "IG-context-" + (re.search(r"/(?:warunit|ops|burial)/([^/\s]+)", page) or [None, page[:30]])[1]
        num = re.search(r"(\d{7,})", page)
        return f"IG-CAMO-{num[1]}" if num else f"IG-{sid}-{page[:40]}"
    if sid == "S22":
        p = re.search(r"с\. (\d+)", page)
        return f"IG-S22-с{p[1] if p else '?'}"
    return f"IG-{sid}"


# ------------------------------------------------------------------- artifacts

artifacts: dict[tuple, dict] = {}
cites_by_owner: dict[str, list[str]] = defaultdict(list)
fact_cites: dict[tuple, list[str]] = defaultdict(list)


def owners_of(rec: Node) -> list[str]:
    return [rec.xref] if rec.tag == "INDI" else members(rec)


def register(sid: str, page: str, rec: Node) -> str:
    key = (sid, page)
    owners = owners_of(rec)
    if key not in artifacts:
        meta = S[sid]
        title = SOUR[f"@{sid}@"].val("TITL")
        arch = ARCH.search(title + " " + page)
        url = URL.search(page) or URL.search(title)
        group = independence_group(sid, page, owners)
        artifacts[key] = dict(
            source_title=title,
            source_url_or_path=url[0].rstrip(".,;)") if url else "",
            source_type=meta["kind"],
            repository_or_archive=meta["repository"],
            archival_reference=arch[1].strip() if arch else "",
            summary=page.replace("\n", " "),
            provenance_level="archival-reference" if arch else ("web" if url else "bibliographic"),
            directness="context" if group.startswith("IG-context") else meta["directness"],
            originality=meta["originality"],
            independence_group=group,
            language_script="ru-Cyrl",
            access_notes=f"GEDCOM @{sid}@",
            persons=set(),
            status="imported-from-gedcom",
            captured_at=IMPORT_DATE,
        )
    artifacts[key]["persons"].update(owners)
    return key


def walk_citations(rec: Node) -> None:
    for child in rec.children:
        if child.tag == "SOUR" and child.value.startswith("@S"):
            key = register(child.value.strip("@"), child.val("PAGE"), rec)
            cites_by_owner[rec.xref].append(key)
        elif child.tag in FACT_TAGS:
            for i, sub in enumerate(child.all("SOUR")):
                key = register(sub.value.strip("@"), sub.val("PAGE"), rec)
                cites_by_owner[rec.xref].append(key)
                fact_cites[(rec.xref, child.tag, id(child))].append(key)


for rec in list(INDI.values()) + list(FAM.values()):
    walk_citations(rec)

# local document scans (OBJE _KIND doc) — separate artifacts with sha256
media: dict[str, dict] = {}
for rec in list(INDI.values()) + list(FAM.values()):
    for obje in rec.all("OBJE"):
        path = obje.val("FILE")
        if obje.val("_KIND") != "doc" or not path:
            continue
        entry = media.setdefault(path, dict(titles=[], persons=set()))
        entry["titles"].append(obje.val("TITL"))
        entry["persons"].update(owners_of(rec))

for path, entry in media.items():
    local = REPO / "public" / path
    digest = hashlib.sha256(local.read_bytes()).hexdigest() if local.is_file() else ""
    artifacts[("MEDIA", path)] = dict(
        source_title=entry["titles"][0],
        source_url_or_path=f"public/{path}",
        source_type=MEDIA["kind"],
        repository_or_archive=MEDIA["repository"],
        summary="; ".join(dict.fromkeys(entry["titles"])),
        provenance_level="local-file",
        directness=MEDIA["directness"],
        originality=MEDIA["originality"],
        independence_group=f"IG-MEDIA-{Path(path).stem}",
        language_script="ru-Cyrl",
        sha256=digest,
        access_notes="файл отсутствует" if not digest else "",
        reliability_notes="Изображение записи, которая может быть процитирована и как SOUR: не считать независимой от неё без проверки (см. curation.MEDIA_GROUPS).",
        persons=entry["persons"],
        status="imported-from-gedcom",
        captured_at=IMPORT_DATE,
    )

artifacts[("ORAL", "family")] = dict(
    source_title="Устные сведения владельца дерева и родственников (июль–август 2026)",
    source_url_or_path="NOTE в public/fedorovka_family.ged; docs/indexing-log.md",
    source_type=ORAL["kind"],
    repository_or_archive=ORAL["repository"],
    summary="Семейная память: состав семей XX века, места жизни, даты, переданные в сообщениях 18.07, 01–02.08 и 06.08.2026.",
    provenance_level="family",
    directness=ORAL["directness"],
    originality=ORAL["originality"],
    independence_group="IG-oral-family",
    language_script="ru-Cyrl",
    reliability_notes="Одна информационная цепочка (владелец дерева); информанты по отдельным сведениям не разделены.",
    persons=set(),
    status="imported-from-gedcom",
    captured_at=IMPORT_DATE,
)

import curation  # noqa: E402  (needs the data above)
import findings  # noqa: E402

for key, art in findings.ARTIFACTS.items():
    art = dict(art)
    owners = art.pop("person_ids")
    artifacts[("NEW", key)] = dict(art, persons=set(owners), status="found-in-case", captured_at=art.pop("captured_at", findings.TODAY))

for path, group in curation.MEDIA_GROUPS.items():
    artifacts[("MEDIA", path)]["independence_group"] = group

AID: dict[tuple, str] = {}
for n, key in enumerate(artifacts, start=1):
    AID[key] = "A-%04d" % n


def resolve(selector) -> str:
    """('S2', 'строка 958') | ('MEDIA', 'file') | ('ORAL', 'family')."""
    kind, needle = selector
    hits = [k for k in artifacts if k[0] == kind and (needle == k[1] if not needle else needle in k[1])]
    if kind == "NEW":
        hits = [k for k in artifacts if k == ("NEW", needle)]
    if not needle and not hits:  # sole citation of a source, whatever its PAGE
        hits = [k for k in artifacts if k[0] == kind]
    if len({artifacts[k]["independence_group"] for k in hits}) == 1:
        hits = hits[:1]  # several citations of one underlying record
    if len(hits) != 1:
        raise SystemExit(f"selector {selector!r}: {len(hits)} matches {hits[:3]}")
    return AID[hits[0]]


# --------------------------------------------------------------------- persons

def date_of(node: Node | None) -> str:
    return node.val("DATE") if node else ""


def living_status(xref: str) -> str:
    p = INDI[xref]
    if p.first("DEAT") or p.first("BURI"):
        return "deceased"
    year = re.search(r"(\d{4})", date_of(p.first("BIRT")))
    if year and int(year[1]) >= 1930:
        return "living"
    return "presumed-deceased" if year else "unknown"


LIVING = {x for x in INDI if living_status(x) == "living"}

persons = []
for xref, p in INDI.items():
    names = [n.value.replace("/", "") for n in p.all("NAME")]
    places = []
    for tag in ("BIRT", "CHR", "DEAT", "BURI", "RESI"):
        for fact in p.all(tag):
            if fact.val("PLAC"):
                places.append(f"{tag}: {fact.val('PLAC')}")
    rel = []
    for famc in p.all("FAMC"):
        fam = FAM[famc.value]
        for role, label in (("HUSB", "отец"), ("WIFE", "мать")):
            if fam.val(role):
                rel.append(f"{label} {pid(fam.val(role))}")
    for fams in p.all("FAMS"):
        fam = FAM[fams.value]
        for m in members(fam):
            if m != xref:
                label = "ребёнок" if m in [c.value for c in fam.all("CHIL")] else "супруг(а)"
                rel.append(f"{label} {pid(m)}")
    living = xref in LIVING
    birth = date_of(p.first("BIRT"))
    if living and birth:
        birth = re.search(r"\d{4}", birth)[0]
    conf = p.val("_CONF")
    role = f"прямая линия, поколение {DIRECT[xref]}" if xref in DIRECT else "боковая/опорная персона"
    persons.append(dict(
        person_id=pid(xref),
        preferred_label=names[0] if names else "",
        living_status=living_status(xref),
        names_as_written="",
        normalized_name_variants="; ".join(names),
        birth_estimate=birth,
        death_estimate=date_of(p.first("DEAT")) if p.first("DEAT") and p.first("DEAT").value != "Y" else ("умер(ла)" if p.first("DEAT") else ""),
        places="" if living else "; ".join(dict.fromkeys(places)),
        historical_jurisdictions="",
        relatives_as_reported="; ".join(rel),
        occupation_or_status="" if living else p.val("OCCU"),
        confession_or_community_as_recorded=p.val("RELI"),
        source_artifact_ids="; ".join(dict.fromkeys(AID[k] for k in cites_by_owner[xref])),
        candidate_status="accepted-in-tree" if conf in ("A", "B") else "hypothesis-in-tree",
        merge_or_split_rationale="",
        notes=f"GEDCOM {xref}; _CONF {conf or '—'}; {role}" + ("; живой человек — данные минимизированы" if living else ""),
    ))

# ------------------------------------------------------- claims & relationships

claims: list[dict] = []
relationships: list[dict] = []
claim_seq = iter(range(1, 10_000))


def new_claim(**row) -> str:
    cid = "C-%04d" % next(claim_seq)
    claims.append(dict(claim_id=cid, **row))
    return cid


def groups_of(aids: list[str]) -> list[str]:
    by_id = {AID[k]: v for k, v in artifacts.items()}
    return sorted({by_id[a]["independence_group"] for a in aids})


curated_edges = {(e["a"], e["type"], e["b"]): e for e in curation.EDGES}
rel_seq = iter(range(1, 10_000))

for fxref, fam in FAM.items():
    parents = [(fam.val("HUSB"), "parent-of"), (fam.val("WIFE"), "parent-of")]
    children = [c.value for c in fam.all("CHIL")]
    pairs = [(p, t, c) for p, t in parents if p for c in children]
    if fam.val("HUSB") and fam.val("WIFE"):
        pairs.append((fam.val("HUSB"), "spouse-of", fam.val("WIFE")))
    for a, rtype, b in pairs:
        edge = curated_edges.pop((a, rtype, b), None)
        in_direct = a in DIRECT and b in DIRECT
        if edge:
            support = [resolve(s) for s in edge["support"]]
            contra = [resolve(s) for s in edge.get("contra", [])]
            text = edge["claim"]
            cid = new_claim(
                claim_text=text,
                subject_person_ids=f"{pid(a)}; {pid(b)}",
                claim_type="relationship",
                artifact_ids="; ".join(support),
                supporting_independence_groups="; ".join(groups_of(support)),
                contradicting_artifact_ids="; ".join(contra),
                status=edge["status"],
                confidence=edge.get("confidence", ""),
                rationale=edge["why"],
                next_action=edge.get("next", ""),
            )
            relationships.append(dict(
                relationship_id="R-%04d" % next(rel_seq),
                person_a_id=pid(a), relationship_type=rtype, person_b_id=pid(b),
                biological_legal_household=edge.get("nature", "biological (presumed)" if rtype == "parent-of" else "marriage"),
                claim_ids=cid,
                supporting_artifact_ids="; ".join(support),
                contradicting_artifact_ids="; ".join(contra),
                independence_groups="; ".join(groups_of(support)),
                status=edge["status"], confidence=edge.get("confidence", ""),
                rationale=edge["why"],
            ))
            continue
        if in_direct:
            raise SystemExit(f"direct-line edge without curation: {a} {rtype} {b} ({fxref})")
        conf = {INDI[a].val("_CONF"), INDI[b].val("_CONF"), fam.val("_CONF")}
        support = list(dict.fromkeys(
            AID[k] for k in cites_by_owner[b] + cites_by_owner[fxref]
            if artifacts[k]["directness"] == "direct"
        ))
        status = "hypothesis" if "C" in conf or not support else "single-source"
        relationships.append(dict(
            relationship_id="R-%04d" % next(rel_seq),
            person_a_id=pid(a), relationship_type=rtype, person_b_id=pid(b),
            biological_legal_household="biological (presumed)" if rtype == "parent-of" else "marriage",
            claim_ids="",
            supporting_artifact_ids="; ".join(support),
            contradicting_artifact_ids="",
            independence_groups="",
            status=status, confidence="",
            rationale=f"Авто-импорт из GEDCOM {fxref} (боковая ветвь): не пересматривалось; артефакты — прямые записи, процитированные в карточке ребёнка/семьи, без оценки независимости.",
        ))

if curated_edges:
    raise SystemExit(f"curated edges not found in GEDCOM: {list(curated_edges)}")

for fact in curation.FACTS:
    support = [resolve(s) for s in fact["support"]]
    contra = [resolve(s) for s in fact.get("contra", [])]
    new_claim(
        claim_text=fact["claim"],
        subject_person_ids="; ".join(pid(x) for x in fact["who"]),
        claim_type=fact["type"],
        artifact_ids="; ".join(support),
        supporting_independence_groups="; ".join(groups_of(support)),
        contradicting_artifact_ids="; ".join(contra),
        status=fact["status"],
        confidence=fact.get("confidence", ""),
        rationale=fact["why"],
        next_action=fact.get("next", ""),
    )

for fact in findings.CLAIMS:
    support = [resolve(s) for s in fact["support"]]
    contra = [resolve(s) for s in fact.get("contra", [])]
    new_claim(
        claim_text=fact["claim"],
        subject_person_ids="; ".join(pid(x) for x in fact["who"]),
        claim_type=fact["type"],
        artifact_ids="; ".join(support),
        supporting_independence_groups="; ".join(groups_of(support)),
        contradicting_artifact_ids="; ".join(contra),
        status=fact["status"],
        confidence="",
        rationale=fact["why"] + " [найдено в ходе исследования дела]",
        next_action=fact.get("next", ""),
    )

for cand in findings.PERSONS:
    row = dict(cand)
    row["source_artifact_ids"] = resolve(row["source_artifact_ids"])
    row.setdefault("notes", "кандидат из исследования дела; в GEDCOM не внесён")
    persons.append(row)

# back-links artifact → claims
claims_by_aid: dict[str, list[str]] = defaultdict(list)
for c in claims:
    for a in (c["artifact_ids"] + ";" + c["contradicting_artifact_ids"]).split(";"):
        if a.strip():
            claims_by_aid[a.strip()].append(c["claim_id"])

artifact_rows = []
for key, art in artifacts.items():
    aid = AID[key]
    persons_ = sorted(art.pop("persons"))
    artifact_rows.append(dict(
        artifact_id=aid,
        person_ids="; ".join(pid(x) for x in persons_ if x in INDI),
        related_claim_ids="; ".join(dict.fromkeys(claims_by_aid[aid])),
        **art,
    ))

# ------------------------------------------------------------------ search log

search_rows = []
sections = re.split(r"^## ", LOG.read_text(encoding="utf-8"), flags=re.M)[1:]
for n, sec in enumerate(sections, start=1):
    title, _, body = sec.partition("\n")
    field = lambda name: (re.search(rf"\*\*{name}:\*\* (.+)", body) or [None, ""])[1].strip()  # noqa: E731
    parts = {m[1]: m[2].strip() for m in re.finditer(r"^### (.+?)\n(.*?)(?=^### |\Z)", body, flags=re.M | re.S)}
    found = parts.get("Найдено (→ внесено в GEDCOM)", "")
    missing = parts.get("Не найдено (отрицательный результат)", "")
    status = "found" if found and not missing else ("not-found-in-searched-scope" if missing and not found else ("partial" if found else "reviewed"))
    refs = sorted({pid(m) for m in re.findall(r"@?(I\d+)@?", sec) if f"@{m}@" in INDI}, key=lambda x: x)
    date = re.search(r"\((\d{2})\.(\d{2})\.(\d{4})\)", title)
    search_rows.append(dict(
        search_id="Q-%04d" % n,
        timestamp=f"{date[3]}-{date[2]}-{date[1]}" if date else "до 2026-10-25 (дата в журнале не указана)",
        target_person_ids="; ".join(refs),
        research_goal=f"{title.strip()} — искали: {field('Искали')}",
        query=field("Искали"),
        language_locale="ru",
        source_or_domain=field("Дело"),
        filters=field("Статус"),
        result_status=status,
        artifact_ids="",
        blocker=" ".join(missing.split())[:1500],
        captcha_attempts="0",
        next_step=" ".join(parts.get("Дальше", "").split())[:1500],
    ))

for row in findings.SEARCHES:
    search_rows.append(dict(
        search_id="Q-%04d" % (len(search_rows) + 1),
        timestamp=row.get("timestamp", findings.TODAY),
        target_person_ids="",
        research_goal=row["goal"], query=row["query"], language_locale="ru",
        source_or_domain=row["source"], filters="",
        result_status=row["status"],
        artifact_ids="; ".join(AID[("NEW", k)] for k in row["artifacts"]),
        blocker=row["blocker"], captcha_attempts="0", next_step=row["next"],
    ))

for xref, p in INDI.items():
    for todo in p.all("_TODO"):
        search_rows.append(dict(
            search_id="Q-%04d" % (len(search_rows) + 1),
            timestamp="план",
            target_person_ids=pid(xref),
            research_goal=f"Открытая задача GEDCOM _TODO {xref}",
            query="", language_locale="ru", source_or_domain="", filters="",
            result_status="planned", artifact_ids="", blocker="", captcha_attempts="0",
            next_step=" ".join(todo.value.split()),
        ))

# ---------------------------------------------------------------------- write

write_csv(CASE / "person-register.csv", header_of("person-register.csv"), persons)
write_csv(CASE / "artifact-register.csv", header_of("artifact-register.csv"), artifact_rows)
write_csv(CASE / "claims-register.csv", header_of("claims-register.csv"), claims)
write_csv(CASE / "relationship-register.csv", header_of("relationship-register.csv"), relationships)
write_csv(CASE / "search-log.csv", header_of("search-log.csv"), search_rows)

print(f"persons={len(persons)} artifacts={len(artifact_rows)} claims={len(claims)} "
      f"relationships={len(relationships)} searches={len(search_rows)} direct={len(DIRECT)}")
