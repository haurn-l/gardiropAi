import pytest
from conftest import call, selected

from gardirop_ai_outfits.contracts import Attributes, Item
from gardirop_ai_outfits.errors import CoreError
from gardirop_ai_outfits.rag import functional_prerequisites


@pytest.mark.parametrize("cuff_type,expected", [(None, False), ("single", False), ("double", True)])
def test_cufflinks_require_known_double_cuff(cuff_type, expected):
    shirt = Item(
        id="shirt",
        title="shirt",
        role="upper",
        metadata_source="test",
        attributes=Attributes(cuff_type=cuff_type),
    )
    cufflinks = Item(
        id="links",
        title="links",
        role="accessory",
        accessory_type="cufflinks",
        metadata_source="test",
    )
    assert functional_prerequisites([shirt, cufflinks]) is expected


def test_tie_clip_requires_actual_tie():
    clip = Item(
        id="clip", title="clip", role="accessory", accessory_type="tie_clip", metadata_source="test"
    )
    tie = Item(
        id="tie", title="tie", role="accessory", accessory_type="tie", metadata_source="test"
    )
    assert not functional_prerequisites([clip])
    assert functional_prerequisites([clip, tie])


def test_replacing_locked_item_fails_atomically(kit):
    ready = selected(kit)
    item_id = ready.context.current_ids[0]
    locked = call(kit, "LOCK_ITEM", item_id=item_id)
    with pytest.raises(CoreError) as exc:
        call(kit, "REPLACE_ITEM", item_id=item_id)
    assert exc.value.code == "LOCKED_ITEM"
    harness, _, _, ctx = kit
    assert (
        harness.store.snapshot("enes", ctx.session_id).context.revision == locked.context.revision
    )


def test_arbitrary_selection_and_old_pool_are_rejected(kit):
    result = call(kit)
    with pytest.raises(CoreError) as exc:
        call(kit, "SELECT_CANDIDATE", candidate_id="fabricated")
    assert exc.value.code == "INVALID_SELECTION"
    call(kit, "SELECT_CANDIDATE", candidate_id=result.candidates[0].id, request_id="first-select")
    with pytest.raises(CoreError) as exc:
        call(kit, "SELECT_CANDIDATE", candidate_id=result.candidates[0].id, request_id="old-pool")
    assert exc.value.code == "INVALID_SELECTION"


def test_no_model_libraries_imported():
    # Test suite itself only needs NumPy/NetworkX/Pydantic/Jinja, not the vision environment.
    import sys

    assert not {"torch", "transformers", "laya", "llama_cpp", "open_clip"} & set(sys.modules)
