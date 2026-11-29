from app.domain import node_registry
from app.schemas.workflows import BusinessRefKind


def test_registry_exposes_required_business_and_base_nodes() -> None:
    definitions = node_registry.list_node_definitions()
    ids = {definition.id for definition in definitions}
    assert {
        "business.project",
        "business.script",
        "business.episode",
        "business.character",
        "business.scene",
        "business.prop",
        "business.media",
        "data.text",
        "data.input",
        "data.output",
    } <= ids
    assert len(node_registry.list_categories()) >= 17

    kinds = {
        definition.business_ref_kind
        for definition in definitions
        if definition.business_ref_kind is not None
    }
    assert kinds == set(BusinessRefKind.__args__)


def test_parameter_schema_and_cycle_policy_are_registry_driven() -> None:
    input_node = node_registry.get_node_definition("data.input")
    assert input_node is not None
    assert node_registry.validate_parameters(input_node, {}) == [("$.name", "缺少必填参数")]
    assert (
        node_registry.validate_parameters(input_node, {"name": "script_input", "fields": []}) == []
    )
    assert input_node.cycle_policy == "forbid"

    loop_node = node_registry.get_node_definition("control.loop")
    assert loop_node is not None
    assert loop_node.cycle_policy == "allow_future"
    assert node_registry.cycle_allowed(loop_node) is True


def test_port_compatibility_is_not_delegated_to_canvas_component() -> None:
    assert node_registry.is_type_compatible("image", "media")
    assert node_registry.is_type_compatible("media", "image")
    assert node_registry.is_type_compatible("script", "script")
    assert not node_registry.is_type_compatible("script", "character")
    assert not node_registry.is_type_compatible("object", "string")
