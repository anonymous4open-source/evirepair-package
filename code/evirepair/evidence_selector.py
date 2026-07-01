from __future__ import annotations

import math
from collections import defaultdict

from .schema import ContextUnit, SelectionResult
from .text import path_terms, term_set


HELPER_HINTS = {
    "compat",
    "fixture",
    "fixtures",
    "helper",
    "helpers",
    "mock",
    "mocks",
    "testutils",
    "util",
    "utils",
}

DOC_CODE_PREFIXES = ("doc/", "docs/", "example/", "examples/", "tutorial/", "tutorials/")
DOC_CODE_HINTS = ("/example", "/examples", "/tutorial", "/tutorials")


class EviRepairSelector:
    name = "evirepair"

    def __init__(self, use_risk: bool = True, use_candidate_edit: bool = False) -> None:
        self.use_risk = use_risk
        self.use_candidate_edit = use_candidate_edit
        if not use_risk:
            self.name = "evirepair_wo_risk"
        if use_candidate_edit:
            self.name = f"{self.name}_candidate_edit"

    def select(
        self,
        issue: str,
        contexts: list[ContextUnit],
        token_budget: int,
        top_k: int,
    ) -> SelectionResult:
        issue_contexts = [c for c in contexts if c.type == "issue"]
        candidates = [c for c in contexts if c.type != "issue"]
        by_id = {c.context_id: c for c in candidates}
        idf_scores = self._annotate_idf_edit_scores(issue, candidates)
        selected: list[ContextUnit] = list(issue_contexts)
        used = sum(c.token_count for c in selected)

        exception_targets = self._exception_target_candidates(candidates)
        same_class_edit = self._same_class_candidates(exception_targets, candidates)
        code_identifiers = self._code_identifier_candidates(candidates)
        alias_support = self._alias_support_candidates(code_identifiers, candidates)
        code_support = self._support_candidates(code_identifiers, candidates)
        direct = self._direct_symptom_candidates(candidates)
        idf_edit = self._idf_edit_candidates(candidates)
        domain = self._domain_candidates(candidates)
        lexical = self._lexical_edit_candidates(candidates)
        candidate_edits = self._candidate_edit_contexts(candidates)
        symptom_anchors = sorted(
            direct,
            key=lambda c: self._priority(c, "symptom"),
            reverse=True,
        )[:2]
        ancestor_edit = self._same_file_edit_candidates(symptom_anchors, candidates, ancestor_only=True)
        symptom_sources = {
            context.source_file
            for context in symptom_anchors
            if context.source_file not in {"<issue>", ""}
        }
        idf_anchors: list[ContextUnit] = []
        idf_anchor_sources: set[str] = set()
        for context in sorted(
            idf_edit,
            key=lambda c: self._priority(c, "idf_edit"),
            reverse=True,
        ):
            if context.source_file in symptom_sources | idf_anchor_sources:
                continue
            idf_anchors.append(context)
            idf_anchor_sources.add(context.source_file)
            if len(idf_anchors) >= 2:
                break
        seed_anchors = self._seed_edit_anchors([], idf_anchors + ancestor_edit, [])
        same_file_edit = self._same_file_edit_candidates(seed_anchors, candidates)
        file_scope = self._file_scope_candidates(direct + domain, candidates)
        support = self._support_candidates(direct, candidates)
        tests = [
            c
            for c in candidates
            if c.type == "test"
            and (self._symptom_coverage(c) > 0 or c.metadata.get("failing_test_hit"))
        ]
        docs = [c for c in candidates if c.type in {"doc", "config"} and self._symptom_coverage(c) > 0]

        phases = [("exception_target", exception_targets, min(2, top_k))]
        phases.append(("same_class_edit", same_class_edit, min(2, top_k)))
        phases.append(("code_identifier", code_identifiers, min(3, top_k)))
        phases.append(("alias_support", alias_support, min(2, top_k)))
        phases.append(("code_support", code_support, min(2, top_k)))
        phases.append(("symptom", direct, min(2, top_k)))
        phases.append(("ancestor_edit", ancestor_edit, min(2, top_k)))
        phases.append(("edit_support", support, min(1, top_k)))
        phases.append(("idf_edit", idf_edit, min(2, top_k)))
        phases.append(("same_file_edit", same_file_edit, min(2, top_k)))
        if self.use_candidate_edit:
            phases.append(("candidate_edit", candidate_edits, min(3, top_k)))
        phases.extend(
            [
                ("lexical_edit", lexical, min(2, top_k)),
                ("edit_support", support, min(3, top_k)),
                ("domain_edit", domain, min(4, top_k)),
                ("file_scope", file_scope, min(3, top_k)),
                ("behavior_constraint", tests, min(2, top_k)),
                ("supporting", docs, min(2, top_k)),
                ("compact_supporting", candidates, top_k),
            ]
        )
        scores: dict[str, float] = {}
        risks: dict[str, float] = {}
        phase_membership: dict[str, list[str]] = defaultdict(list)
        for phase, phase_candidates, phase_limit in phases:
            ranked = sorted(
                phase_candidates,
                key=lambda c: self._priority(c, phase),
                reverse=True,
            )
            added_in_phase = 0
            phase_source_files: set[str] = set()
            for context in ranked:
                if context.context_id not in by_id:
                    continue
                if context.context_id in {c.context_id for c in selected}:
                    continue
                if phase == "idf_edit":
                    selected_source_files = {
                        c.source_file
                        for c in selected
                        if c.type != "issue" and c.source_file not in {"<issue>", ""}
                    }
                    if context.source_file in selected_source_files | phase_source_files:
                        continue
                if added_in_phase >= phase_limit:
                    break
                if len([c for c in selected if c.type != "issue"]) >= top_k:
                    break
                risk = self._risk_score(context)
                structurally_supported = (
                    context.metadata.get("support_kind") == "called_definition"
                    and (
                        context.structural_distance is None
                        or context.structural_distance < 4
                    )
                )
                strong_issue_anchor = (
                    phase == "exception_target"
                    or context.metadata.get("exception_target_hit")
                    or int(context.metadata.get("failing_test_target_count", 0)) > 0
                    or int(context.metadata.get("code_identifier_count", 0)) >= 2
                )
                if (
                    self.use_risk
                    and risk >= 0.65
                    and phase != "behavior_constraint"
                    and not structurally_supported
                    and not strong_issue_anchor
                ):
                    risks[context.context_id] = risk
                    continue
                if used + context.token_count > token_budget:
                    continue
                selected.append(context)
                added_in_phase += 1
                if phase == "idf_edit" and context.source_file not in {"<issue>", ""}:
                    phase_source_files.add(context.source_file)
                used += context.token_count
                scores[context.context_id] = self._priority(context, phase)
                risks[context.context_id] = risk
                phase_membership[context.context_id].append(phase)
            if len([c for c in selected if c.type != "issue"]) >= top_k:
                break

        return SelectionResult(
            method=self.name,
            selected_contexts=selected,
            prompt_tokens=used,
            metadata={
                "use_risk": self.use_risk,
                "use_candidate_edit": self.use_candidate_edit,
                "scores": scores,
                "risk_scores": risks,
                "phases": dict(phase_membership),
                "idf_edit_scores": idf_scores,
            },
        )

    def _direct_symptom_candidates(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        return [
            c
            for c in contexts
            if c.metadata.get("direct_mention")
            and (
                c.type in {"function", "file", "config"}
                or c.metadata.get("stack_frame_hit")
            )
            and not self._doc_example_code(c)
            and not (
                c.type == "test"
                and c.metadata.get("generic_symbol_mention")
                and not c.metadata.get("stack_frame_hit")
            )
        ]

    def _exception_target_candidates(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        exact_targets = [
            c
            for c in contexts
            if c.type in {"function", "file", "config"}
            and c.metadata.get("exception_target_hit")
            and not self._doc_example_code(c)
        ]
        if exact_targets:
            return exact_targets
        return [
            c
            for c in contexts
            if c.type in {"function", "file", "config"}
            and int(c.metadata.get("failing_test_target_count", 0)) > 0
            and not self._doc_example_code(c)
        ]

    def _code_identifier_candidates(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        return [
            c
            for c in contexts
            if c.type in {"function", "file", "config"}
            and int(c.metadata.get("code_identifier_count", 0)) > 0
            and not self._doc_example_code(c)
        ]

    def _alias_support_candidates(
        self,
        anchors: list[ContextUnit],
        contexts: list[ContextUnit],
    ) -> list[ContextUnit]:
        candidates: list[ContextUnit] = []
        for anchor in anchors:
            anchor_name = str(anchor.metadata.get("defined_name") or "").lower()
            if not anchor_name:
                continue
            if anchor_name in {"__init__", "__call__", "__iter__", "__len__", "__repr__", "__str__"}:
                continue
            if "_" not in anchor_name and not anchor_name.startswith("__") and len(anchor_name) < 8:
                continue
            matching_calls = {
                call
                for call in anchor.metadata.get("calls", [])
                if str(call).split(".")[-1].lower() == anchor_name
            }
            if not matching_calls:
                continue
            seed_score = self._priority(anchor, "code_identifier")
            for context in contexts:
                if context.context_id == anchor.context_id or context.type not in {"function", "file"}:
                    continue
                defined = str(context.metadata.get("defined_name") or "").lower()
                qualname = str(context.metadata.get("qualname") or "").lower()
                if defined != anchor_name and not any(str(call).lower().endswith(f".{defined}") for call in matching_calls):
                    continue
                context.metadata["support_kind"] = "called_definition"
                context.metadata["alias_support"] = True
                context.metadata["same_file_seed_score"] = max(
                    float(context.metadata.get("same_file_seed_score", 0.0)),
                    seed_score,
                )
                if context.structural_distance is None or context.structural_distance < 4:
                    context.structural_distance = 1
                candidates.append(context)
        return candidates

    def _same_class_candidates(
        self,
        anchors: list[ContextUnit],
        contexts: list[ContextUnit],
    ) -> list[ContextUnit]:
        class_prefixes: dict[str, set[str]] = defaultdict(set)
        seed_scores: dict[str, float] = {}
        for anchor in anchors:
            qualname = str(anchor.metadata.get("qualname") or anchor.symbol or "")
            if "." not in qualname or anchor.source_file in {"<issue>", ""}:
                continue
            class_prefix = qualname.rsplit(".", 1)[0]
            if not class_prefix:
                continue
            class_prefixes[anchor.source_file].add(class_prefix)
            seed_scores[anchor.source_file] = max(
                seed_scores.get(anchor.source_file, 0.0),
                self._priority(anchor, "exception_target"),
            )
        if not class_prefixes:
            return []

        candidates: list[ContextUnit] = []
        for context in contexts:
            prefixes = class_prefixes.get(context.source_file)
            if not prefixes or context.type != "function":
                continue
            qualname = str(context.metadata.get("qualname") or context.symbol or "")
            if any(qualname.startswith(f"{prefix}.") and qualname != prefix for prefix in prefixes):
                if context.metadata.get("exception_target_hit"):
                    continue
                context.metadata["same_file_seed_score"] = seed_scores.get(context.source_file, 0.0)
                context.metadata["support_kind"] = "same_exception_class"
                if context.structural_distance is None or context.structural_distance < 4:
                    context.structural_distance = 1
                candidates.append(context)
        return candidates

    def _domain_candidates(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        return [
            c
            for c in contexts
            if c.type in {"function", "file"}
            and (
                int(c.metadata.get("path_signal_count", 0)) > 0
                or int(c.metadata.get("symbol_signal_count", 0)) > 0
            )
        ]

    def _idf_edit_candidates(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        return [
            c
            for c in contexts
            if c.type in {"function", "file"}
            and not self._doc_example_code(c)
            and float(c.metadata.get("idf_edit_score", 0.0)) >= 0.06
        ]

    def _candidate_edit_contexts(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        return [
            c
            for c in contexts
            if c.type in {"function", "file"}
            and (
                float(c.similarity_score or 0.0) > 0.04
                or int(c.metadata.get("issue_overlap_count", 0)) >= 2
                or c.metadata.get("direct_mention")
            )
        ]

    def _seed_edit_anchors(
        self,
        direct: list[ContextUnit],
        idf_edit: list[ContextUnit],
        domain: list[ContextUnit],
    ) -> list[ContextUnit]:
        by_file: dict[str, ContextUnit] = {}
        for context in sorted(
            direct + idf_edit + domain,
            key=lambda c: max(
                self._priority(c, "idf_edit"),
                self._priority(c, "domain_edit"),
            ),
            reverse=True,
        ):
            if context.source_file in {"<issue>", ""}:
                continue
            if context.source_file not in by_file:
                by_file[context.source_file] = context
            if len(by_file) >= 8:
                break
        return list(by_file.values())

    def _same_file_edit_candidates(
        self,
        anchors: list[ContextUnit],
        contexts: list[ContextUnit],
        ancestor_only: bool = False,
    ) -> list[ContextUnit]:
        seed_scores = {
            anchor.source_file: max(
                self._priority(anchor, "idf_edit"),
                self._priority(anchor, "domain_edit"),
            )
            for anchor in anchors
            if anchor.source_file not in {"<issue>", ""}
        }
        if not seed_scores:
            return []
        anchor_qualnames: dict[str, list[str]] = defaultdict(list)
        for anchor in anchors:
            qualname = str(anchor.metadata.get("qualname") or anchor.symbol or "")
            if anchor.source_file not in {"<issue>", ""} and qualname:
                anchor_qualnames[anchor.source_file].append(qualname)

        candidates: list[ContextUnit] = []
        for context in contexts:
            if context.source_file not in seed_scores:
                continue
            if context.type not in {"function", "file"} or self._doc_example_code(context):
                continue
            qualname = str(context.metadata.get("qualname") or context.symbol or "")
            ancestor_anchor = bool(
                qualname
                and any(
                    anchor_qual != qualname and anchor_qual.startswith(f"{qualname}.")
                    for anchor_qual in anchor_qualnames.get(context.source_file, [])
                )
            )
            if ancestor_only and not ancestor_anchor:
                continue
            overlap = int(context.metadata.get("issue_overlap_count", 0))
            path_signal = int(context.metadata.get("path_signal_count", 0))
            symbol_signal = int(context.metadata.get("symbol_signal_count", 0))
            if (
                float(context.metadata.get("idf_edit_score", 0.0)) >= 0.04
                or float(context.similarity_score or 0.0) >= 0.02
                or overlap >= 2
                or path_signal > 0
                or symbol_signal > 0
            ):
                context.metadata["same_file_seed_score"] = seed_scores[context.source_file]
                context.metadata["ancestor_anchor"] = bool(
                    context.metadata.get("ancestor_anchor") or ancestor_anchor
                )
                context.metadata["support_kind"] = context.metadata.get("support_kind") or "same_file_edit"
                if context.structural_distance is None or context.structural_distance < 4:
                    context.structural_distance = min(context.structural_distance or 2, 2)
                candidates.append(context)
        return candidates

    def _lexical_edit_candidates(self, contexts: list[ContextUnit]) -> list[ContextUnit]:
        candidates: list[ContextUnit] = []
        for context in contexts:
            if context.type not in {"function", "file"} or self._doc_example_code(context):
                continue
            overlap = int(context.metadata.get("issue_overlap_count", 0))
            similarity = float(context.similarity_score or 0.0)
            path_signal = int(context.metadata.get("path_signal_count", 0))
            symbol_signal = int(context.metadata.get("symbol_signal_count", 0))
            if (
                similarity >= 0.12
                or overlap >= 8
                or symbol_signal >= 2
                or (path_signal >= 2 and overlap >= 4)
            ):
                candidates.append(context)
        return candidates

    def _file_scope_candidates(
        self,
        anchors: list[ContextUnit],
        contexts: list[ContextUnit],
    ) -> list[ContextUnit]:
        anchor_files = {
            c.source_file
            for c in anchors
            if c.source_file not in {"<issue>", ""}
            and c.type in {"function", "file", "config"}
            and (
                int(c.metadata.get("path_signal_count", 0)) > 0
                or c.metadata.get("direct_file_mention")
                or c.metadata.get("stack_frame_hit")
            )
        }
        if not anchor_files:
            return []
        scoped: list[ContextUnit] = []
        for context in contexts:
            if context.source_file not in anchor_files or context.type not in {"function", "file"}:
                continue
            if (
                self._symptom_coverage(context) > 0
                or int(context.metadata.get("path_signal_count", 0)) > 0
                or int(context.metadata.get("symbol_signal_count", 0)) > 0
            ):
                if context.structural_distance is None or context.structural_distance < 4:
                    context.structural_distance = min(context.structural_distance or 2, 2)
                context.metadata["support_kind"] = context.metadata.get("support_kind") or "same_file_scope"
                scoped.append(context)
        return scoped

    def _support_candidates(
        self,
        direct: list[ContextUnit],
        contexts: list[ContextUnit],
    ) -> list[ContextUnit]:
        called_names: set[str] = set()
        same_files: set[str] = set()
        for context in direct:
            called_names.update(context.metadata.get("calls", []))
            same_files.add(context.source_file)

        support: list[ContextUnit] = []
        for context in contexts:
            defined = context.metadata.get("defined_name") or ""
            qualname = context.metadata.get("qualname") or ""
            if defined in called_names or qualname in called_names:
                support.append(context)
                if context.structural_distance is None or context.structural_distance < 4:
                    context.structural_distance = 1
                    context.metadata["support_kind"] = "called_definition"
            elif context.source_file in same_files and self._symptom_coverage(context) > 0:
                support.append(context)
                if context.structural_distance is None or context.structural_distance < 4:
                    context.structural_distance = 2
                    context.metadata["support_kind"] = "same_file_symptom"
        return support

    def _priority(self, context: ContextUnit, phase: str) -> float:
        coverage = self._symptom_coverage(context)
        similarity = float(context.similarity_score or 0.0)
        structural = 1.0 / (1.0 + float(context.structural_distance or 3))
        compactness = 1.0 / (1.0 + context.token_count / 400.0)
        path_signal = int(context.metadata.get("path_signal_count", 0))
        symbol_signal = int(context.metadata.get("symbol_signal_count", 0))
        overlap_count = int(context.metadata.get("issue_overlap_count", 0))
        idf_edit_score = float(context.metadata.get("idf_edit_score", 0.0))
        failing_test_target_count = int(context.metadata.get("failing_test_target_count", 0))
        exception_target_count = int(context.metadata.get("exception_target_count", 0))
        exception_attribute_count = int(context.metadata.get("exception_attribute_count", 0))
        code_identifier_count = int(context.metadata.get("code_identifier_count", 0))
        code_identifier_weight = min(3, code_identifier_count)
        stack_depth = float(context.metadata.get("stack_depth_max") or context.metadata.get("stack_depth_min") or 0)
        stack_leaf_bonus = min(3.5, 0.16 * stack_depth) if context.metadata.get("stack_frame_hit") else 0.0
        package_init_penalty = self._package_init_penalty(context)
        dunder_accessor_bonus = 0.0
        if str(context.symbol or "") == "__getattr__" and any(
            str(term).startswith("__") for term in context.metadata.get("code_identifier_terms", [])
        ):
            dunder_accessor_bonus = 2.0
        if phase == "exception_target":
            risk = self._risk_score(context) if self.use_risk else 0.0
            return (
                4.0
                + 2.8 * exception_target_count
                + 1.8 * exception_attribute_count
                + 1.6 * failing_test_target_count
                + stack_leaf_bonus
                + dunder_accessor_bonus
                + 1.2 * similarity
                + 0.45 * path_signal
                + 0.35 * symbol_signal
                + 0.12 * overlap_count
                + 0.25 * compactness
                - 0.4 * risk
                - package_init_penalty
            )
        if phase == "idf_edit":
            risk = self._risk_score(context) if self.use_risk else 0.0
            direct_bonus = 0.0
            if context.metadata.get("stack_frame_hit"):
                direct_bonus += 1.8
            if context.metadata.get("direct_symbol_mention"):
                direct_bonus += 1.4
            if context.metadata.get("direct_file_mention"):
                direct_bonus += 0.8
            if context.metadata.get("direct_path_mention"):
                direct_bonus += min(1.5, 0.6 * path_signal)
            return (
                2.2
                + 4.0 * idf_edit_score
                + 0.9 * direct_bonus
                + 0.25 * symbol_signal
                + 0.55 * code_identifier_weight
                + 0.15 * path_signal
                + 0.15 * compactness
                - risk
                - package_init_penalty
            )
        if phase == "lexical_edit":
            risk = self._risk_score(context) if self.use_risk else 0.0
            doc_penalty = 1.3 if self._doc_example_code(context) else 0.0
            return (
                2.0
                + 2.4 * similarity
                + 0.12 * overlap_count
                + 0.8 * symbol_signal
                + 0.45 * code_identifier_weight
                + 0.35 * path_signal
                + 0.2 * compactness
                - risk
                - doc_penalty
                - package_init_penalty
            )
        if phase in {"same_file_edit", "ancestor_edit", "same_class_edit"}:
            risk = self._risk_score(context) if self.use_risk else 0.0
            seed_score = float(context.metadata.get("same_file_seed_score", 0.0))
            ancestor_bonus = 1.8 if context.metadata.get("ancestor_anchor") else 0.0
            class_bonus = 2.2 if context.metadata.get("support_kind") == "same_exception_class" else 0.0
            return (
                1.9
                + ancestor_bonus
                + class_bonus
                + 0.18 * seed_score
                + 2.8 * idf_edit_score
                + 1.3 * similarity
                + 0.12 * overlap_count
                + 0.55 * symbol_signal
                + 0.45 * code_identifier_weight
                + 0.25 * path_signal
                + 0.25 * compactness
                + 0.35 * coverage
                - risk
                - package_init_penalty
            )
        mention_bonus = 0.0
        if context.metadata.get("stack_frame_hit"):
            mention_bonus += 2.0 + stack_leaf_bonus
        if context.metadata.get("failing_test_hit"):
            if context.type == "test" and phase == "behavior_constraint":
                mention_bonus += 1.8
            elif phase in {"file_scope", "edit_support", "domain_edit"}:
                mention_bonus += 0.5
        if failing_test_target_count:
            mention_bonus += min(1.8, 1.1 * failing_test_target_count)
        if context.metadata.get("exception_target_hit"):
            mention_bonus += 2.4
        if code_identifier_weight:
            mention_bonus += min(2.0, 0.9 * code_identifier_weight) + dunder_accessor_bonus
        if context.metadata.get("direct_symbol_mention"):
            mention_bonus += 1.6
        elif context.metadata.get("direct_file_mention"):
            mention_bonus += 0.8
        if context.metadata.get("direct_path_mention"):
            mention_bonus += min(2.2, 0.9 * path_signal)
        if symbol_signal:
            mention_bonus += min(1.6, 0.8 * symbol_signal)
        if context.metadata.get("generic_symbol_mention") and not (path_signal or symbol_signal):
            mention_bonus -= 0.9
        if self._doc_example_code(context) and phase != "supporting":
            mention_bonus -= 1.4
        if phase in {"edit_support", "code_support", "alias_support"} and context.metadata.get("support_kind") == "called_definition":
            mention_bonus += 1.2
        if phase == "alias_support" and context.metadata.get("alias_support"):
            mention_bonus += 2.2
        if phase == "file_scope" and context.metadata.get("support_kind") in {"same_file_scope", "same_file_symptom"}:
            mention_bonus += 1.4
        if context.type == "test" and phase != "behavior_constraint":
            mention_bonus -= 0.6
        risk = self._risk_score(context) if self.use_risk else 0.0
        structurally_supported = (
            context.metadata.get("support_kind") == "called_definition"
            and (
                context.structural_distance is None
                or context.structural_distance < 4
            )
        )
        if phase == "edit_support" and structurally_supported:
            risk = 0.0
        phase_bonus = {
            "symptom": 2.0,
            "exception_target": 2.8,
            "idf_edit": 2.0,
            "code_identifier": 2.8,
            "alias_support": 2.8,
            "code_support": 2.4,
            "lexical_edit": 2.0,
            "domain_edit": 2.1,
            "candidate_edit": 1.8,
            "same_file_edit": 2.0,
            "same_class_edit": 2.1,
            "ancestor_edit": 2.0,
            "file_scope": 1.9,
            "edit_support": 1.6,
            "behavior_constraint": 1.2,
            "supporting": 0.7,
            "compact_supporting": 0.2,
        }[phase]
        return (
            phase_bonus
            + mention_bonus
            + 0.9 * coverage
            + 0.7 * similarity
            + 0.5 * structural
            + 0.3 * compactness
            + 0.35 * path_signal
            + 0.25 * symbol_signal
            - risk
            - package_init_penalty
        )

    def _symptom_coverage(self, context: ContextUnit) -> float:
        overlap = set(context.metadata.get("issue_overlap_terms", []))
        if not overlap:
            return 0.0
        denom = max(8, len(set(context.metadata.get("symbols", []))))
        return min(1.0, len(overlap) / denom * 4)

    def _risk_score(self, context: ContextUnit) -> float:
        similarity = float(context.similarity_score or 0.0)
        mentioned = bool(context.metadata.get("mentioned_in_issue"))
        structural_distance = context.structural_distance
        helper_path = bool(HELPER_HINTS & set(term_set(context.source_file)))
        long_context = context.token_count >= 600
        overlap_count = int(context.metadata.get("issue_overlap_count", 0))

        risk = 0.0
        if structural_distance is not None and structural_distance >= 4:
            risk += 0.75
        if similarity >= 0.25 and not mentioned and structural_distance is None:
            risk += 0.45
        if structural_distance is not None and structural_distance >= 4 and not mentioned:
            risk += 0.15
        if helper_path and not mentioned:
            risk += 0.25
        if long_context and not mentioned:
            risk += 0.25
        if overlap_count >= 3 and not mentioned and structural_distance is None:
            risk += 0.25
        if context.type == "doc" and similarity >= 0.2 and not mentioned:
            risk += 0.15
        if context.metadata.get("failing_test_hit"):
            risk = max(0.0, risk - 0.35)
        if int(context.metadata.get("failing_test_target_count", 0)) > 0:
            risk = max(0.0, risk - 0.25)
        if context.metadata.get("exception_target_hit"):
            risk = max(0.0, risk - 0.45)
        return min(1.0, risk)

    def _package_init_penalty(self, context: ContextUnit) -> float:
        source = context.source_file.replace("\\", "/").lower()
        if not source.endswith("/__init__.py") and source != "__init__.py":
            return 0.0
        if context.metadata.get("direct_file_mention") or context.metadata.get("stack_frame_hit"):
            return 0.0
        return 0.7

    def _doc_example_code(self, context: ContextUnit) -> bool:
        source = context.source_file.replace("\\", "/").lower()
        return source.startswith(DOC_CODE_PREFIXES) or any(hint in source for hint in DOC_CODE_HINTS)

    def _annotate_idf_edit_scores(
        self,
        issue: str,
        contexts: list[ContextUnit],
    ) -> dict[str, float]:
        issue_terms = {term for term in term_set(issue) if len(term) >= 3}
        if not issue_terms:
            return {}
        doc_terms = {context.context_id: self._context_terms(context) for context in contexts}
        doc_count = len(contexts)
        df = {term: 0 for term in issue_terms}
        for terms in doc_terms.values():
            for term in issue_terms & terms:
                df[term] += 1
        idf = {
            term: math.log(1.0 + (doc_count + 1.0) / (df.get(term, 0) + 1.0))
            for term in issue_terms
        }
        denom = sum(idf.values()) or 1.0
        scores: dict[str, float] = {}
        for context in contexts:
            terms = doc_terms[context.context_id]
            score = sum(idf[term] for term in issue_terms & terms) / denom
            context.metadata["idf_edit_score"] = score
            scores[context.context_id] = score
        return scores

    def _context_terms(self, context: ContextUnit) -> set[str]:
        terms = set(context.metadata.get("symbols", []))
        terms.update(path_terms(context.source_file))
        if context.symbol:
            terms.update(term_set(context.symbol))
        defined_name = context.metadata.get("defined_name")
        if defined_name:
            terms.update(term_set(str(defined_name)))
        return terms
