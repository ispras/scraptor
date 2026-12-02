from common_utils.html_utils import extract_by_xpath
from common_utils.text_utils import normalize_text

from .schemas import PageFingerprint
from .utils import get_texts_f1


class CrossPageVoter:
    """Choose the XPath with the highest mean F1 against identified seed-page texts."""

    def invoke(
        self,
        page_xpaths: dict[str, str],
        uuid_to_fingerprint: dict[str, PageFingerprint],
        page_to_resolved_texts: dict[str, list[str]],
    ) -> tuple[str, dict]:
        unique_xpaths = list(dict.fromkeys(xpath for xpath in page_xpaths.values() if xpath))
        candidates = self._build_candidates(unique_xpaths, uuid_to_fingerprint)
        winner, scores, pages = self._select(candidates, page_to_resolved_texts)
        return winner, {
            "page_candidates": page_xpaths,
            "unique_candidates": unique_xpaths,
            "winner_selector": winner,
            "voting_method": "self_agreement_f1",
            "candidate_scores": scores,
            "evaluated_pages": pages,
        }

    @staticmethod
    def _build_candidates(
        unique_xpaths: list[str],
        uuid_to_fingerprint: dict[str, PageFingerprint],
    ) -> dict[int, dict]:
        """Build the extraction matrix across seed pages.

        Returns:
            A dictionary keyed by zero-based candidate index. Each record has
            xpath and extractions_on_pages, which maps page UUIDs to lists of
            normalized extracted texts. An invalid XPath yields an empty list
            for the page.
        """
        candidates = {}
        for idx, xpath in enumerate(unique_xpaths):
            extractions = {}
            for page_uuid, fingerprint in uuid_to_fingerprint.items():
                extracted_texts, is_valid = extract_by_xpath(fingerprint.source_page.clean_dom, xpath)
                extractions[page_uuid] = [normalize_text(text) for text in extracted_texts] if is_valid else []
            candidates[idx] = {"xpath": xpath, "extractions_on_pages": extractions}
        return candidates

    @staticmethod
    def _select(candidates: dict[int, dict], page_to_resolved_texts: dict[str, list[str]]):
        if not candidates:
            return "", {}, 0

        eligible_pages = [page_uuid for page_uuid, texts in page_to_resolved_texts.items() if texts]
        candidate_scores = {
            idx: (
                sum(
                    get_texts_f1(
                        expected=page_to_resolved_texts[page_uuid],
                        extracted=candidate["extractions_on_pages"].get(page_uuid, []),
                    )
                    for page_uuid in eligible_pages
                ) / len(eligible_pages)
                if eligible_pages else 0.0
            )
            for idx, candidate in candidates.items()
        }
        self_agreement_idx = min(
            candidates,
            key=lambda idx: (-candidate_scores[idx], len(candidates[idx]["xpath"]), idx),
        )
        return candidates[self_agreement_idx]["xpath"], candidate_scores, len(eligible_pages)
