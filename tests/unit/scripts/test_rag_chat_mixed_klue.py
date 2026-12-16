import json
from copy import deepcopy

import pytest

from scripts import rag_chat_mixed_klue as mixed
from scripts import rag_chat_panels as panels
from scripts.rag_growth_prepare import digest
from scripts.rag_growth_tydi_ko import encode, sha


def test_locked_questions_and_distractors_are_separate():
    spec = mixed.reservation()
    klue = spec["klue"]
    extra = spec["wiki"]["documents"]
    assert len(set(klue["questions"])) == 80
    assert len(set(klue["documents"])) == 405
    assert len({r["wikipedia_id"] for r in extra}) == 107
    assert {r["query_id"] for r in extra} == set(klue["questions"])
    assert all(x["overlap"] > 0 for x in extra)
    assert set(klue["documents"]).isdisjoint(d["id"] for d in extra)
    for name in ("round-1", "round-2", "round-3"):
        earlier = panels._round_spec(name, "klue")
        assert set(klue["questions"]).isdisjoint(earlier["questions"])
        assert set(klue["documents"]).isdisjoint(earlier["documents"])


def test_mixed_reservation_and_source_digest_are_mandatory(tmp_path, monkeypatch):
    file = tmp_path / "wrong"
    file.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        mixed.mixed_panel(tmp_path / "never-loaded", file)
    monkeypatch.setattr(mixed, "MIXED_LOCK", file)
    with pytest.raises(ValueError, match="reservation"):
        mixed.reservation()


def test_only_the_background_can_change():
    original = [{"id": str(i), "title": f"기사 {i}", "content": f"원문 {i}"} for i in range(405)]
    qs = [{"id": str(i), "question": f"질문 {i}"} for i in range(80)]
    labels = [{"id": str(i), "source_id": str(i), "answerable": i < 40} for i in range(80)]
    panel = {"corpus": original, "labels": labels, "questions": qs}
    before = deepcopy(panel)
    articles = [{"id": str(i), "title": f"추가 {i}", "text": f"본문 {i}"} for i in range(107)]
    rows = [
        {
            "id": digest(d["text"])[:20],
            "wikipedia_id": d["id"],
            "query_id": str(i % 80),
            "overlap": 2,
        }
        for i, d in enumerate(articles)
    ]
    docs = [
        {"id": r["id"], "title": d["title"], "content": d["text"]}
        for r, d in zip(rows, articles, strict=True)
    ]
    expected = {**panel, "corpus": sorted(original + docs, key=lambda d: d["id"])}
    spec = {
        "klue": {"fingerprint": sha(encode(panel))},
        "wiki": {"documents": rows},
        "fingerprint": sha(encode(expected)),
    }
    assert mixed._add_background(panel, spec, articles[::-1]) == expected
    assert panel == before
    articles[0]["text"] += "!"
    with pytest.raises(ValueError, match="background article"):
        mixed._add_background(panel, spec, articles)
    labels[0]["source_id"] = rows[0]["id"]
    spec["klue"]["fingerprint"] = sha(encode(panel))
    with pytest.raises(ValueError, match="sources"):
        mixed._add_background(panel, spec, articles)


def test_prior_hit_lists_are_identical_to_the_earlier_digests():
    spec = panels.indexed_reservation()
    assert panels.reservation_sha("round-5") == sha(panels.INDEXED_LOCK.read_bytes())
    prior = json.loads(mixed.PRIOR_RANKINGS.read_bytes())
    reserved = spec["panels"]["round-5"]["klue"]
    sources = set(reserved["klue"]["documents"])
    assert len(sources) == 80
    assert len(set(reserved["klue"]["questions"])) == 80
    assert len(reserved["wiki"]["documents"]) == 432
    assert sum(row["count"] for row in spec["prior_index"].values()) == 436
    both = set()
    for name, hits in prior.items():
        public = json.loads(panels.LOCK.with_name(f"rag-chat-model-{name}.json").read_bytes())
        assert sha(encode(hits)) == public["panels"]["klue"]["ranking"]
        assert sha(encode(hits)) == spec["prior_index"][name]["ranking_sha256"]
        assert sources.isdisjoint(doc for query in hits for doc in query)
        original = panels._round_spec(name, "klue")
        assert set(original["questions"]).isdisjoint(reserved["klue"]["questions"])
        both.update(original["documents"])
    assert sources <= both
    assert sources.isdisjoint(mixed.reservation()["klue"]["documents"])
    assert panels._round_spec("round-5", "tydi")["documents_count"] == 3121
    with pytest.raises(ValueError, match="mixed loader"):
        panels._round_spec("round-5", "klue")


def test_prior_question_source_and_all_returned_documents_are_excluded(monkeypatch, tmp_path):
    rank = [["seen", "also-seen"]]
    raw = sha(encode(rank))
    hashes = {"count": 1, "ranking_sha256": raw, "never_returned_sha256": sha(encode(["unused"]))}
    original = {"documents": ["source", "seen", "also-seen", "unused"], "questions": ["q"]}
    monkeypatch.setattr(panels, "_round_spec", lambda *args: original)
    names = ["round-1", "round-2", "round-3"]
    audit = dict.fromkeys(names, hashes)
    rankings = dict.fromkeys(names, rank)
    monkeypatch.setattr(panels, "LOCK", tmp_path / "holdout.json")
    for name in names:
        (tmp_path / f"rag-chat-model-{name}.json").write_bytes(
            encode({"panels": {"klue": {"ranking": raw}}})
        )
    assert mixed._check_prior_rankings(audit, rankings, {"q": "source"}) == {"unused"}
    with pytest.raises(ValueError, match="set of previously"):
        mixed._check_prior_rankings(audit, rankings, {"q": "unused"})
    rankings["round-1"] = [["also-seen", "seen"]]
    # Published results bind the order, not just a set of visible documents.
    with pytest.raises(ValueError, match="rankings"):
        mixed._check_prior_rankings(audit, rankings, {"q": "source"})


def test_next_indexed_panel_excludes_prior_qa_and_search_hits():
    previous = panels.indexed_reservation()["panels"]["round-5"]["klue"]
    lock = panels.indexed_reservation("round-6")
    choice = lock["panels"]["round-6"]["klue"]
    assert sha(encode(lock)) == panels.reservation_sha("round-6")
    assert lock["parent_indexed_sha256"] == panels.reservation_sha("round-5")
    assert panels._round_spec("round-6", "tydi")["documents_count"] == 3196
    assert len(set(choice["klue"]["questions"])) == 80
    ids = set(choice["klue"]["documents"])
    assert len(ids) == 80
    wiki = {x["id"] for x in choice["wiki"]["documents"]}
    assert len(wiki) == 432
    assert not ids.intersection(previous["klue"]["documents"])
    assert not ids.intersection(wiki)
    earlier = mixed.reservation()
    assert not wiki.intersection(
        x["id"] for x in previous["wiki"]["documents"] + earlier["wiki"]["documents"]
    )
    history = json.loads(mixed.PRIOR_RANKINGS.read_bytes())
    history["round-4"] = json.loads(mixed.MIXED_RANKING.read_bytes())
    for name, found in history.items():
        prior = earlier["klue"] if name == "round-4" else panels._round_spec(name, "klue")
        assert ids.isdisjoint(key for hits in found for key in hits)
        assert set(choice["klue"]["questions"]).isdisjoint(prior["questions"])
        assert sha(encode(found)) == lock["prior_index"][name]["ranking_sha256"]
    assert len(ids.intersection(earlier["klue"]["documents"])) == 15


def test_next_reservation_cannot_change_or_select_an_unknown_round(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="Unknown indexed"):
        panels.indexed_reservation("unknown")
    path = tmp_path / "reserve.json"
    contents = panels.indexed_reservation("round-6")
    contents["parent_indexed_sha256"] = "bad"
    path.write_bytes(encode(contents))
    monkeypatch.setattr(panels, "INDEXED_NEXT", path)
    with pytest.raises(ValueError, match="Changed next"):
        panels.indexed_reservation("round-6")
    monkeypatch.setattr(panels, "INDEXED_NEXT_SHA", sha(path.read_bytes()))
    with pytest.raises(ValueError, match="Unrelated next"):
        panels.indexed_reservation("round-6")


def test_archived_panel_excludes_every_previous_hit_and_all_earlier_questions():
    lock = panels.indexed_reservation("round-7")
    assert sha(encode(lock)) == panels.reservation_sha("round-7")
    assert lock["parent_next_sha256"] == panels.reservation_sha("round-6")
    assert panels._round_spec("round-7", "tydi")["documents_count"] == 3346
    raw = mixed.ARCHIVED_RANKINGS.read_bytes()
    assert sha(raw) == lock["proof_sha256"]
    original = json.loads(raw)
    spec = lock["panels"]["round-7"]["klue"]
    selected = set(spec["klue"]["documents"])
    assert len(selected) == 80
    assert len(spec["wiki"]["documents"]) == 432
    pool = set()
    for key, archive in original.items():
        hits = archive["rankings"]
        assert sha(encode(hits)) == lock["prior_index"][key]["ordered_sha256"]
        assert len(hits) == len(archive["questions"])
        assert selected.isdisjoint(doc for ids in hits for doc in ids)
        assert set(spec["klue"]["questions"]).isdisjoint(archive["questions"])
        pool.update(archive["documents"])
    assert selected <= pool
    for name in ("round-5", "round-6"):
        previous = panels.indexed_reservation(name)["panels"][name]["klue"]
        assert selected.isdisjoint(previous["klue"]["documents"])
        assert {x["id"] for x in spec["wiki"]["documents"]}.isdisjoint(
            x["id"] for x in previous["wiki"]["documents"]
        )


def test_archived_ranking_is_verified_before_loading_source_text(tmp_path, monkeypatch):
    path = tmp_path / "ranking.json"
    path.write_bytes(b"{}")
    monkeypatch.setattr(mixed, "ARCHIVED_RANKINGS", path)
    with pytest.raises(ValueError, match="archived retrieval history"):
        mixed._archived_sources([], panels.indexed_reservation("round-7"))


def test_replayed_sources_and_backgrounds_are_disjoint_across_both_rounds():
    lock = panels.indexed_reservation("round-8")
    assert lock == panels.indexed_reservation("round-9")
    assert sha(encode(lock)) == panels.REPLAY_SHA
    assert lock["parent_archived_sha256"] == panels.ARCHIVED_SHA
    raw = mixed.REPLAY_RANKINGS.read_bytes()
    assert sha(raw) == lock["proof_sha256"]
    sources = json.loads(raw)
    hits = {key for panel in sources.values() for ids in panel["rankings"] for key in ids}
    used = {q for panel in sources.values() for q in panel["questions"]}
    eligible = set(lock["eligible"])
    assert len(eligible) == 407
    assert eligible.isdisjoint(hits)
    for name in ("round-5", "round-6", "round-7"):
        existing = panels.indexed_reservation(name)["panels"][name]["klue"]
        hits.update(existing["klue"]["documents"])
        hits.update(doc["id"] for doc in existing["wiki"]["documents"])
    tydi_ids = set()
    for name, count in (("round-8", 2475), ("round-9", 2292)):
        assert panels.reservation_sha(name) == panels.REPLAY_SHA
        spec = lock["panels"][name]["klue"]
        first = set(spec["klue"]["documents"])
        extra = {doc["id"] for doc in spec["wiki"]["documents"]}
        assert len(first) == 80 and first <= eligible
        assert len(extra) == 432 and extra.isdisjoint(first)
        assert {doc["query_id"] for doc in spec["wiki"]["documents"]} == set(
            spec["klue"]["questions"]
        )
        assert used.isdisjoint(spec["klue"]["questions"])
        assert hits.isdisjoint(first | extra)
        hits.update(first | extra)
        used.update(spec["klue"]["questions"])
        ty = panels._round_spec(name, "tydi")
        assert ty["documents_count"] == count
        assert len(set(ty["questions"])) == 40
        assert len(set(ty["documents"])) == 80
        assert tydi_ids.isdisjoint(ty["documents"])
        tydi_ids.update(ty["documents"])


def test_replay_rejects_a_changed_reservation_or_ancestor(tmp_path, monkeypatch):
    lock = panels.indexed_reservation("round-8")
    lock["parent_archived_sha256"] = "other"
    path = tmp_path / "replay.json"
    path.write_bytes(encode(lock))
    monkeypatch.setattr(panels, "REPLAY_LOCK", path)
    with pytest.raises(ValueError, match="Changed replay"):
        panels.indexed_reservation("round-9")
    monkeypatch.setattr(panels, "REPLAY_SHA", sha(path.read_bytes()))
    with pytest.raises(ValueError, match="Unrelated replay"):
        panels.indexed_reservation("round-8")


def test_replay_checks_historical_hits_at_the_observed_depth():
    data = {"corpus": ["a", "b", "c", "d"], "questions": ["q"]}
    history = {
        "rag-passage-trial/klue/final/" + key + ".json": sha(encode(value))
        for key, value in data.items()
    }
    record = {
        "fingerprint": sha(encode(data)),
        "historical_rank_sha256": sha(encode([["a", "b", "c"]])),
    }
    mixed._check_replay("trial", data, record, [["a", "b", "c", "d"]], history)
    with pytest.raises(ValueError, match="original observations"):
        mixed._check_replay("trial", data, record, [["b", "a", "c", "d"]], history)
    with pytest.raises(ValueError, match="Historical inputs"):
        mixed._check_replay("trial", {**data, "questions": ["changed"]}, record, [], history)


def test_replay_ranking_cannot_be_edited_to_release_a_previously_seen_document(
    tmp_path, monkeypatch
):
    path = tmp_path / "ranks.json"
    proof = json.loads(mixed.REPLAY_RANKINGS.read_bytes())
    proof["prior-chat"]["rankings"][0] = []
    path.write_bytes(encode(proof))
    monkeypatch.setattr(mixed, "REPLAY_RANKINGS", path)
    with pytest.raises(ValueError, match="archived retrieval history"):
        mixed._archived_sources([], panels.indexed_reservation("round-9"), replay=True)


def test_unused_archives_skip_earlier_questions_and_every_reconstructed_hit():
    lock = panels.indexed_reservation("round-10")
    assert lock == panels.indexed_reservation("round-11")
    assert sha(encode(lock)) == panels.UNUSED_SHA
    assert lock["parent_replay_sha256"] == panels.REPLAY_SHA
    raw = mixed.UNUSED_RANKINGS.read_bytes()
    assert sha(raw) == lock["proof_sha256"]
    archives = json.loads(raw)
    assert set(archives) == {"final", "replication"}
    blocked = set()
    questions = set()
    for key, archive in archives.items():
        assert len(archive["questions"]) == len(archive["rankings"]) == 36
        assert len(set(archive["documents"])) == 512
        record = lock["prior_index"][key]
        assert record["original"]["split"] == "holdout"
        assert sha(encode(archive["rankings"])) == record["ranking_sha256"]
        for hit in archive["rankings"]:
            assert 0 < len(set(hit)) == len(hit) <= 8
            assert set(hit) <= set(archive["documents"])
            blocked.update(hit)
        questions.update(archive["questions"])
    eligible = set(lock["eligible"])
    assert len(eligible) == 301 and eligible.isdisjoint(blocked)
    seen_ty = set()
    for i in range(1, 12):
        name = f"round-{i}"
        ty = panels._round_spec(name, "tydi")
        assert seen_ty.isdisjoint(ty["documents"])
        seen_ty.update(ty["documents"])
        if i < 4:
            core = panels._round_spec(name, "klue")
            extra = set()
        else:
            spec = (
                mixed.reservation()
                if i == 4
                else panels.indexed_reservation(name)["panels"][name]["klue"]
            )
            core = spec["klue"]
            extra = {x["id"] for x in spec["wiki"]["documents"]}
        if i >= 10:
            assert panels.reservation_sha(name) == panels.UNUSED_SHA
            chosen = set(core["documents"])
            assert len(chosen) == 80 and chosen <= eligible
            assert len(extra) == 432 and extra.isdisjoint(chosen)
            assert blocked.isdisjoint(chosen | extra)
            assert questions.isdisjoint(core["questions"])
            assert {r["query_id"] for r in spec["wiki"]["documents"]} == set(core["questions"])
            assert ty["documents_count"] == {10: 3353, 11: 2517}[i]
            assert len(set(ty["questions"])) == 40 and len(set(ty["documents"])) == 80
        blocked.update(core["documents"])
        blocked.update(extra)
        questions.update(core["questions"])


def test_unused_reservation_rejects_altered_ancestor_and_search_order(tmp_path, monkeypatch):
    lock = panels.indexed_reservation("round-10")
    target = tmp_path / "changed.json"
    target.write_bytes(encode({**lock, "parent_replay_sha256": "0" * 64}))
    monkeypatch.setattr(panels, "UNUSED_LOCK", target)
    with pytest.raises(ValueError, match="Changed unused"):
        panels.indexed_reservation("round-10")
    monkeypatch.setattr(panels, "UNUSED_SHA", sha(target.read_bytes()))
    with pytest.raises(ValueError, match="Unrelated unused"):
        panels.indexed_reservation("round-11")
    rankings = json.loads(mixed.UNUSED_RANKINGS.read_bytes())
    rankings["final"]["rankings"][0].pop()
    target.write_bytes(encode(rankings))
    monkeypatch.setattr(mixed, "UNUSED_RANKINGS", target)
    with pytest.raises(ValueError, match="Changed archived"):
        mixed._archived_sources([], lock)


def test_unexecuted_inputs_cannot_be_replaced_by_a_development_dataset():
    lock = panels.indexed_reservation("round-10")
    record = deepcopy(lock["prior_index"]["final"])
    record["original"]["split"] = "development"
    with pytest.raises(ValueError, match="held-out archive"):
        mixed._check_unused("final", {}, record, {})


def test_replay_only_excludes_any_observed_first_hit_and_all_question_articles(
    monkeypatch, tmp_path
):
    rows = [{"guid": "old", "context": "과거 질문의 원문"}]
    previous = digest(rows[0]["context"])[:20]
    hits = [["first", "other", "eligible", previous], ["other", "first"]]
    archive = {"batch": {"questions": ["old"], "rankings": hits}}
    proof = tmp_path / "rankings.json"
    proof.write_bytes(encode(archive))
    monkeypatch.setattr(mixed, "ARCHIVED_RANKINGS", proof)
    monkeypatch.setattr(mixed, "_archived_sources", lambda *args: set())
    lock = {
        "proof_sha256": sha(proof.read_bytes()),
        "observed_top1_sha256": {"batch": sha(encode([["first"], ["other"]]))},
        "source_count": 1,
        "source_pool_sha256": sha(encode(["eligible"])),
    }
    assert mixed._replay_only_sources(rows, lock) == {"eligible"}
    swapped = {**lock, "observed_top1_sha256": {"batch": sha(encode([["other"], ["first"]]))}}
    with pytest.raises(ValueError, match="first hits"):
        mixed._replay_only_sources(rows, swapped)
    with pytest.raises(ValueError, match="source pool"):
        mixed._replay_only_sources(rows, {**lock, "source_count": 2})
    proof.write_bytes(encode({}))
    with pytest.raises(ValueError, match="replay-only evidence"):
        mixed._replay_only_sources(rows, lock)


def test_replay_only_has_its_own_history_and_disjoint_official_panels():
    lock = panels.indexed_reservation("round-12")
    assert lock["parent_unused_sha256"] == panels.UNUSED_SHA
    assert sha(encode(lock)) == panels.REPLAY_ONLY_SHA
    ranks = json.loads(mixed.ARCHIVED_RANKINGS.read_bytes())
    first, later, old_questions = set(), set(), set()
    for name, group in ranks.items():
        hits = group["rankings"]
        assert sha(encode([hit[:1] for hit in hits])) == lock["observed_top1_sha256"][name]
        first.update(hit[0] for hit in hits)
        later.update(doc for hit in hits for doc in hit[1:])
        old_questions.update(group["questions"])
    used, wiki, ty_docs, ty_questions = set(), set(), set(), set()
    for i in range(1, 16):
        name = f"round-{i}"
        ty = panels._round_spec(name, "tydi")
        if i < 4:
            core = panels._round_spec(name, "klue")
            extra = set()
        else:
            spec = (
                mixed.reservation()
                if i == 4
                else panels.indexed_reservation(name)["panels"][name]["klue"]
            )
            core = spec["klue"]
            extra = {doc["id"] for doc in spec["wiki"]["documents"]}
        articles = set(core["documents"])
        if i >= 12:
            assert panels.reservation_sha(name) == panels.REPLAY_ONLY_SHA
            assert spec["corpus_kind"] == "replay-only"
            assert len(articles) == len(set(core["questions"])) == 80
            assert len(extra) == 432 and not extra & (wiki | used | articles)
            assert articles <= later - first - used - wiki
            assert old_questions.isdisjoint(core["questions"])
            assert len(set(ty["questions"])) == 40 and ty_questions.isdisjoint(ty["questions"])
            assert len(set(ty["documents"])) == 80 and ty_docs.isdisjoint(ty["documents"])
            assert set(ty["shards"]) == ({"11"} if i == 12 else {str(j) for j in range(2, 12)})
        used.update(articles)
        old_questions.update(core["questions"])
        wiki.update(extra)
        ty_docs.update(ty["documents"])
        ty_questions.update(ty["questions"])


def test_new_reservation_and_every_input_shard_must_be_verified(tmp_path, monkeypatch):
    spec = panels.indexed_reservation("round-12")
    path = tmp_path / "changed.json"
    path.write_bytes(encode({**spec, "parent_unused_sha256": "0" * 64}))
    monkeypatch.setattr(panels, "REPLAY_ONLY_LOCK", path)
    with pytest.raises(ValueError, match="Changed replay-only"):
        panels.indexed_reservation("round-12")
    monkeypatch.setattr(panels, "REPLAY_ONLY_SHA", sha(path.read_bytes()))
    with pytest.raises(ValueError, match="Unrelated replay-only"):
        panels.indexed_reservation("round-13")
    (tmp_path / "train-00011-of-00012.parquet").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="checksum"):
        panels._shard_members(tmp_path, spec["panels"]["round-12"]["tydi"])


def test_indexed_tydi_separates_seven_unreturned_backgrounds_from_fresh_sources():
    name = panels.INDEXED_TYDI_ROUND
    lock = panels.indexed_reservation(name)
    assert sha(encode(lock)) == panels.reservation_sha(name) == panels.INDEXED_TYDI_SHA
    assert lock["parent_replay_only_sha256"] == panels.REPLAY_ONLY_SHA
    assert len(lock["tydi_prior_rankings_sha256"]) == 15
    for ranks in lock["tydi_prior_rankings_sha256"].values():
        assert set(ranks) == {"original-search", "baseline", "candidate"}
        assert ranks["baseline"] == ranks["candidate"]
    k = lock["panels"][name]["klue"]
    assert k["corpus_kind"] == "indexed-union"
    assert len(set(k["klue"]["documents"])) == len(set(k["klue"]["questions"])) == 80
    extra = {x["id"] for x in k["wiki"]["documents"]}
    assert len(extra) == 432 and not extra.intersection(k["klue"]["documents"])
    ty = panels._round_spec(name, "tydi")
    assert len(set(ty["documents"])) == 80 and len(set(ty["questions"])) == 40
    assert ty["documents_count"] == 2862
    receipts = ty["indexed_questions"]
    assert len(receipts) == len({x["article"] for x in receipts}) == 7
    assert len({x["question"] for x in receipts} & set(ty["questions"])) == 7
    assert sum(x["passages"] for x in receipts) == 316
    overlap = set()
    for i in range(1, 16):
        prev = f"round-{i}"
        earlier = panels._round_spec(prev, "tydi")
        assert not set(ty["questions"]).intersection(earlier["questions"])
        included = set(ty["documents"]).intersection(earlier["documents"])
        assert included == {x["article"] for x in receipts if x["source_round"] == prev}
        assert not included or i <= 12
        overlap.update(included)
        if i < 4:
            core = panels._round_spec(prev, "klue")
        else:
            old = (
                mixed.reservation()
                if i == 4
                else panels.indexed_reservation(prev)["panels"][prev]["klue"]
            )
            core = old["klue"]
            assert extra.isdisjoint(x["id"] for x in old["wiki"]["documents"])
        assert extra.isdisjoint(core["documents"])
        assert set(k["klue"]["questions"]).isdisjoint(core["questions"])
    assert len(overlap) == 7


def test_indexed_tydi_rejects_replaced_receipts_and_unrelated_input(tmp_path, monkeypatch):
    name = panels.INDEXED_TYDI_ROUND
    lock = panels.indexed_reservation(name)
    ty = deepcopy(lock["panels"][name]["tydi"])
    ty["indexed_questions"].pop()
    with pytest.raises(ValueError, match="overlap"):
        panels._verify_indexed_tydi(ty, {})
    lock["parent_replay_only_sha256"] = "changed"
    path = tmp_path / "indexed.json"
    path.write_bytes(encode(lock))
    monkeypatch.setattr(panels, "INDEXED_TYDI_LOCK", path)
    with pytest.raises(ValueError, match="Changed indexed TyDi"):
        panels.indexed_reservation(name)
    monkeypatch.setattr(panels, "INDEXED_TYDI_SHA", sha(path.read_bytes()))
    with pytest.raises(ValueError, match="Unrelated indexed TyDi"):
        panels.indexed_reservation(name)
