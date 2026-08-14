from pathlib import Path

import pytest

from drain3_mcp_server.service import Drain3Service
from drain3_mcp_server.settings import Settings


def test_train_groups_similar_logs_and_extracts_parameters(service: Drain3Service) -> None:
    first = service.train("User 123 logged in from 10.0.0.1")
    second = service.train("User 456 logged in from 10.0.0.2")

    assert first.cluster_id == second.cluster_id
    assert second.cluster_size == 2
    assert second.template == "User <NUM> logged in from <IP>"
    assert [parameter.value for parameter in second.parameters] == ["456", "10.0.0.2"]
    assert [parameter.mask_name for parameter in second.parameters] == ["NUM", "IP"]


def test_match_does_not_create_a_cluster(service: Drain3Service) -> None:
    service.train("connected to host 10.0.0.1 on port 443")
    before = service.stats()

    matched = service.match("connected to host 10.0.0.2 on port 8443")
    unmatched = service.match("a completely unrelated message")

    assert matched.matched is True
    assert matched.template == "connected to host <IP> on port <NUM>"
    assert unmatched.matched is False
    assert service.stats() == before


def test_batch_summary(service: Drain3Service) -> None:
    result = service.process_many(
        ["job 1 completed", "job 2 completed", "worker failed"], mode="train"
    )

    assert result.total == 3
    assert result.matched == 3
    assert result.unmatched == 0
    assert result.changed >= 2
    assert service.stats().total_messages == 3


def test_templates_support_sorting_and_pagination(service: Drain3Service) -> None:
    service.train("alpha fixed message")
    service.train("beta fixed message")
    service.train("beta fixed message")

    page = service.list_templates(sort_by="cluster_size", descending=True, limit=1)

    assert page.total == 2
    assert len(page.templates) == 1
    assert page.templates[0].cluster_size == 2


def test_explicit_save_and_restore(tmp_path: Path) -> None:
    settings = Settings(state_path=tmp_path / "state.bin")
    original = Drain3Service(settings)
    original.train("request 42 completed in 19 ms")
    saved = original.save()

    restored = Drain3Service(settings)

    assert saved.saved is True
    assert Path(saved.state_path or "").is_file()
    assert restored.stats().cluster_count == 1
    assert restored.match("request 99 completed in 21 ms").matched is True


def test_memory_only_mode(service: Drain3Service, tmp_path: Path) -> None:
    memory_service = Drain3Service(Settings(state_path=None))
    memory_service.train("hello 1")

    result = memory_service.save()

    assert result.saved is False
    assert result.state_path is None


@pytest.mark.parametrize("message", ["", "   "])
def test_rejects_empty_logs(service: Drain3Service, message: str) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        service.train(message)


def test_rejects_oversized_batches(tmp_path: Path) -> None:
    service = Drain3Service(Settings(state_path=None, max_batch_size=2))

    with pytest.raises(ValueError, match="maximum is 2"):
        service.process_many(["one", "two", "three"], mode="train")

