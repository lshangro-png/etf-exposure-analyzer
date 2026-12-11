"""The app warns when saved benchmark results describe a different holdings
snapshot from the one loaded; these helpers decide that."""

from etf_analyzer.benchmark import dataset_differences, snapshot_description


def test_description_of_a_small_index(ab_index):
    d = snapshot_description(ab_index)
    assert (d["E"], d["N"], d["U"]) == (ab_index.num_etfs, ab_index.num_records, ab_index.num_securities)
    assert len(d["as_of"]) == 1


def test_same_dataset_has_no_differences_and_each_change_is_reported(ab_index):
    d = snapshot_description(ab_index)
    assert dataset_differences(d, dict(d)) == []
    newer = dict(d, N=d["N"] + 1, as_of=["2099-01-01"])
    diff = dataset_differences(d, newer)
    assert len(diff) == 2 and diff[0].startswith("holding records") and "holdings dates" in diff[1]
    assert dataset_differences({}, d)  # results saved without dataset info count as different
