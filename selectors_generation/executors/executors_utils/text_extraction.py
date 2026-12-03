from datasets import Dataset


class TextExtractionMixin:
    def build_per_page_attr_to_gt(
        self, dataset: Dataset, measured_attrs: set[str]
    ) -> dict:
        """
        Args:
            dataset: HF dataset with `uuid` and `annotations` fields.
            Here `annotations` is list of {"xpath": , "text": , "labels": } where `xpath` is optional.

            measured_attrs: label2id without none
        Returns:
            Page uuid -> attr -> [gt texts]
        """
        return {
            page["uuid"]: self.build_attr_to_gt(page["annotations"], measured_attrs)
            for page in dataset
        }

    def build_attr_to_gt(
        self,
        annotations: list[dict],
        measured_attrs: set[str],
    ) -> dict[str, list[str]]:
        """
        Args:
            annotations: List of {"xpath": , "text": , "labels": } where `xpath` is optional
            measured_attrs: label2id without none
        Returns:
            Attr -> [gt texts]
        """
        attr_to_gt = {attr: [] for attr in measured_attrs}
        for ann in annotations:
            if (label := ann["labels"][0]) in measured_attrs:
                attr_to_gt[label].append(ann["text"])
        return attr_to_gt

    def build_per_page_attr_to_gt_pred(
        self,
        per_page_attr_to_gt: dict,
        per_page_attr_to_extracted: dict,
    ) -> dict:
        """
        Args:
            per_page_attr_to_gt: Page uuid -> attr -> [gt texts]
            per_page_attr_to_extracted: Page uuid -> attr -> [extracted texts]
        Returns:
            Page uuid -> 'gt'/'pred' -> attr -> [texts]
        """
        per_page_attr_to_gt_pred = {}
        for uuid in per_page_attr_to_gt:
            per_page_attr_to_gt_pred[uuid] = {
                "gt": per_page_attr_to_gt[uuid],
                "pred": per_page_attr_to_extracted[uuid],
            }
        return per_page_attr_to_gt_pred
