from __future__ import annotations

from technopdf.tools.operation_contracts import list_operation_contracts


def test_operation_contracts_map_to_upstream_names_and_python_services() -> None:
    contracts = list_operation_contracts()
    names = [contract.spec.name for contract in contracts]

    assert names == [
        "doc_combine",
        "doc_split",
        "page_extract",
        "page_rotate",
        "page_delete",
        "page_move",
        "text_extract",
        "text_find",
        "page_render",
        "doc_save",
    ]
    assert all(contract.spec.name == contract.upstream_name for contract in contracts)
    assert all(contract.python_service for contract in contracts)
    assert all(contract.spec.input_schema["additionalProperties"] is False for contract in contracts)


def test_mutating_contracts_are_not_marked_read_only() -> None:
    contracts = {contract.spec.name: contract.spec for contract in list_operation_contracts()}

    assert contracts["text_find"].read_only
    assert contracts["text_extract"].read_only
    assert contracts["page_rotate"].destructive
    assert contracts["page_delete"].destructive
    assert contracts["doc_combine"].input_schema["properties"]["sources"]["items"] == {
        "type": "string",
        "minLength": 1,
    }
    assert contracts["page_move"].input_schema["properties"]["page_order"]["items"]["minimum"] == 1
