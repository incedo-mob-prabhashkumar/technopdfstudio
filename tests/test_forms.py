from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    RectangleObject,
    TextStringObject,
)

from technopdf.pdf.forms import create_form_fields, fill_form_fields, list_form_fields
from technopdf.pdf.operations import UnsupportedDocumentError


def _appearance(writer: PdfWriter, width: int = 16, height: int = 16) -> object:
    stream = DecodedStreamObject()
    stream.set_data(b"q Q")
    stream[NameObject("/Type")] = NameObject("/XObject")
    stream[NameObject("/Subtype")] = NameObject("/Form")
    stream[NameObject("/BBox")] = RectangleObject((0, 0, width, height))
    stream[NameObject("/Resources")] = DictionaryObject()
    return writer._add_object(stream)


def _make_form(path: Path, *, xfa: bool = False, readonly: bool = False, scripted: bool = False) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
            }
        )
    )
    annotations = ArrayObject()
    fields = ArrayObject()

    text_field = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject("Name"),
            NameObject("/V"): TextStringObject("Before"),
            NameObject("/Rect"): RectangleObject((10, 260, 180, 282)),
            NameObject("/F"): NumberObject(4),
            NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
        }
    )
    if readonly:
        text_field[NameObject("/Ff")] = NumberObject(1)
    text_ref = writer._add_object(text_field)
    fields.append(text_ref)
    annotations.append(text_ref)

    checkbox_on = _appearance(writer)
    checkbox_off = _appearance(writer)
    checkbox_field = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Btn"),
            NameObject("/T"): TextStringObject("Agree"),
            NameObject("/V"): NameObject("/Off"),
            NameObject("/AS"): NameObject("/Off"),
            NameObject("/Rect"): RectangleObject((10, 230, 26, 246)),
            NameObject("/F"): NumberObject(4),
            NameObject("/AP"): DictionaryObject(
                {
                    NameObject("/N"): DictionaryObject(
                        {NameObject("/Off"): checkbox_off, NameObject("/Yes"): checkbox_on}
                    )
                }
            ),
        }
    )
    checkbox_ref = writer._add_object(checkbox_field)
    fields.append(checkbox_ref)
    annotations.append(checkbox_ref)

    dropdown_field = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Ch"),
            NameObject("/T"): TextStringObject("Country"),
            NameObject("/Ff"): NumberObject(131072),
            NameObject("/Opt"): ArrayObject([TextStringObject("CA"), TextStringObject("US")]),
            NameObject("/V"): TextStringObject("CA"),
            NameObject("/Rect"): RectangleObject((10, 195, 160, 220)),
            NameObject("/F"): NumberObject(4),
            NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
        }
    )
    dropdown_ref = writer._add_object(dropdown_field)
    fields.append(dropdown_ref)
    annotations.append(dropdown_ref)

    radio_parent = DictionaryObject(
        {
            NameObject("/FT"): NameObject("/Btn"),
            NameObject("/T"): TextStringObject("Choice"),
            NameObject("/Ff"): NumberObject(32768),
            NameObject("/V"): NameObject("/A"),
        }
    )
    radio_parent_ref = writer._add_object(radio_parent)
    radio_a_ref = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Widget"),
                NameObject("/Parent"): radio_parent_ref,
                NameObject("/Rect"): RectangleObject((10, 160, 26, 176)),
                NameObject("/F"): NumberObject(4),
                NameObject("/AP"): DictionaryObject(
                    {
                        NameObject("/N"): DictionaryObject(
                            {NameObject("/Off"): checkbox_off, NameObject("/A"): checkbox_on}
                        )
                    }
                ),
            }
        )
    )
    radio_b_ref = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Widget"),
                NameObject("/Parent"): radio_parent_ref,
                NameObject("/Rect"): RectangleObject((30, 160, 46, 176)),
                NameObject("/F"): NumberObject(4),
                NameObject("/AP"): DictionaryObject(
                    {
                        NameObject("/N"): DictionaryObject(
                            {NameObject("/Off"): checkbox_off, NameObject("/B"): checkbox_on}
                        )
                    }
                ),
            }
        )
    )
    radio_parent[NameObject("/Kids")] = ArrayObject([radio_a_ref, radio_b_ref])
    fields.append(radio_parent_ref)
    annotations.extend((radio_a_ref, radio_b_ref))
    page[NameObject("/Annots")] = annotations

    acro_form = DictionaryObject(
        {
            NameObject("/Fields"): fields,
            NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/Helv"): font})}),
            NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
        }
    )
    if xfa:
        acro_form[NameObject("/XFA")] = TextStringObject("unsupported")
    if scripted:
        acro_form[NameObject("/AA")] = DictionaryObject()
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(acro_form)
    with path.open("wb") as stream:
        writer.write(stream)
    return path.read_bytes()


def test_list_and_fill_text_checkbox_dropdown_and_radio_fields(tmp_path: Path) -> None:
    source = tmp_path / "form.pdf"
    source_bytes = _make_form(source)
    fields = list_form_fields(source, approved_read_roots=(tmp_path,))
    by_name = {field["name"]: field for field in fields}
    assert set(by_name) == {"Name", "Agree", "Country", "Choice"}
    assert by_name["Name"]["type"] == "text" and by_name["Name"]["value"] == "Before"
    assert by_name["Agree"]["type"] == "checkbox" and "Yes" in by_name["Agree"]["options"]
    assert by_name["Country"]["type"] == "dropdown" and by_name["Country"]["options"] == ["CA", "US"]
    assert by_name["Choice"]["type"] == "radio" and by_name["Choice"]["options"] == ["A", "B"]

    output = tmp_path / "filled.pdf"
    result = fill_form_fields(
        source,
        output,
        {"Name": "Ada Lovelace", "Agree": True, "Country": "US", "Choice": "B"},
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )

    assert result.page_count == 1
    output_fields = PdfReader(output).get_fields()
    assert output_fields is not None
    assert output_fields["Name"]["/V"] == "Ada Lovelace"
    assert output_fields["Agree"]["/V"] == "/Yes"
    assert output_fields["Country"]["/V"] == "US"
    assert output_fields["Choice"]["/V"] == "/B"
    filled_text_widget = PdfReader(output).pages[0]["/Annots"][0].get_object()
    assert filled_text_widget.get("/AP", {}).get("/N") is not None
    radio_widgets = [
        annotation.get_object()
        for annotation in PdfReader(output).pages[0]["/Annots"]
        if annotation.get_object().get("/Parent") is not None
    ]
    assert [str(widget.get("/AS")) for widget in radio_widgets] == ["/Off", "/B"]
    assert PdfReader(source).get_fields()["Name"]["/V"] == "Before"
    assert source.read_bytes() == source_bytes


def test_form_filling_rejects_xfa_readonly_invalid_choices_and_unknown_fields(tmp_path: Path) -> None:
    source = tmp_path / "form.pdf"
    _make_form(source)
    roots = {"approved_read_roots": (tmp_path,), "approved_write_roots": (tmp_path,)}
    for values, message in (
        ({"missing": "value"}, "does not exist"),
        ({"Country": "MX"}, "available choices"),
        ({"Agree": "yes"}, "boolean value"),
        ({"Name": "x" * 5000}, "at most 4096"),
    ):
        with pytest.raises(ValueError, match=message):
            fill_form_fields(source, tmp_path / "out.pdf", values, **roots)
        assert not (tmp_path / "out.pdf").exists()

    xfa = tmp_path / "xfa.pdf"
    _make_form(xfa, xfa=True)
    with pytest.raises(UnsupportedDocumentError, match="XFA"):
        list_form_fields(xfa, approved_read_roots=(tmp_path,))
    readonly = tmp_path / "readonly.pdf"
    _make_form(readonly, readonly=True)
    assert next(
        field for field in list_form_fields(readonly, approved_read_roots=(tmp_path,)) if field["name"] == "Name"
    )["read_only"]
    with pytest.raises(ValueError, match="read-only"):
        fill_form_fields(readonly, tmp_path / "readonly-output.pdf", {"Name": "Change"}, **roots)
    scripted = tmp_path / "scripted.pdf"
    _make_form(scripted, scripted=True)
    with pytest.raises(UnsupportedDocumentError, match="scripted"):
        list_form_fields(scripted, approved_read_roots=(tmp_path,))


def test_create_form_fields_builds_widgets_and_preserves_source_content(tmp_path: Path) -> None:
    source = tmp_path / "blank.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    page[NameObject("/Contents")] = writer._add_object(DecodedStreamObject())
    with source.open("wb") as stream:
        writer.write(stream)
    source_bytes = source.read_bytes()
    output = tmp_path / "created-form.pdf"

    result = create_form_fields(
        source,
        output,
        [
            {
                "type": "text",
                "name": "Name",
                "page_number": 1,
                "x": 20,
                "y": 250,
                "width": 150,
                "height": 24,
                "default_value": "Ada",
            },
            {
                "type": "checkbox",
                "name": "Agree",
                "page_number": 1,
                "x": 20,
                "y": 210,
                "width": 16,
                "height": 16,
                "default_value": True,
            },
            {
                "type": "dropdown",
                "name": "Country",
                "page_number": 1,
                "x": 20,
                "y": 170,
                "width": 120,
                "height": 24,
                "options": ["CA", "US"],
                "default_value": "US",
            },
            {
                "type": "radio",
                "name": "Choice",
                "page_number": 1,
                "x": 20,
                "y": 120,
                "width": 16,
                "height": 16,
                "options": ["A", "B"],
                "default_value": "B",
            },
        ],
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )

    assert result.page_count == 1
    fields = PdfReader(output).get_fields()
    assert fields is not None
    assert set(fields) == {"Name", "Agree", "Country", "Choice"}
    assert fields["Name"]["/V"] == "Ada"
    assert fields["Agree"]["/V"] == "/Yes"
    assert fields["Country"]["/V"] == "US"
    assert str(fields["Choice"]["/V"]) == "/B"
    widgets = [annotation.get_object() for annotation in PdfReader(output).pages[0]["/Annots"]]
    assert len(widgets) == 5
    assert widgets[0].get("/AP", {}).get("/N") is not None
    assert [str(widget.get("/AS")) for widget in widgets[-2:]] == ["/Off", "/B"]
    listed = list_form_fields(output, approved_read_roots=(tmp_path,))
    assert {field["name"] for field in listed} == set(fields)
    assert source.read_bytes() == source_bytes


def test_create_form_fields_refuses_invalid_geometry_names_and_unsafe_pages(tmp_path: Path) -> None:
    source = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    with source.open("wb") as stream:
        writer.write(stream)
    roots = {"approved_read_roots": (tmp_path,), "approved_write_roots": (tmp_path,)}
    base = {"type": "text", "name": "Name", "page_number": 1, "x": 10, "y": 10, "width": 20, "height": 12}
    for changes, message in (
        ({"name": "Parent.Name"}, "without periods"),
        ({"x": 90, "width": 20}, "falls outside"),
        ({"page_number": 2}, "between 1 and 1"),
    ):
        with pytest.raises(ValueError, match=message):
            create_form_fields(source, tmp_path / "invalid.pdf", [{**base, **changes}], **roots)
        assert not (tmp_path / "invalid.pdf").exists()


def test_fill_form_session_command_uses_revision_and_approval(tmp_path: Path) -> None:

    from technopdf.sessions import DocumentSessionManager
    from technopdf.tools.commands import build_session_executor
    from technopdf.tools.executor import CallerPolicy

    source = tmp_path / "session-form.pdf"
    _make_form(source)
    manager = DocumentSessionManager()
    document_id = manager.open(
        source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        working_directory=tmp_path,
    )
    try:
        executor = build_session_executor(manager)
        policy = CallerPolicy(
            caller_id="form-test",
            allowed_tools=frozenset({"pdf_form_fields", "pdf_form_fill"}),
            allowed_documents=frozenset({document_id}),
            can_mutate=True,
            allowed_read_roots=(tmp_path,),
            allowed_write_roots=(tmp_path,),
        )
        read_result = executor.execute(
            "pdf_form_fields",
            {"document_id": document_id, "expected_revision": 0},
            policy=policy,
            document_id=document_id,
        )
        assert len(read_result.content["fields"]) == 4
        args = {"document_id": document_id, "expected_revision": 0, "fields": {"Name": "Grace"}}
        approval = executor.issue_approval(
            caller_id=policy.caller_id, tool_name="pdf_form_fill", document_id=document_id, arguments=args
        )
        result = executor.execute(
            "pdf_form_fill", args, policy=policy, document_id=document_id, approval_token=approval.token
        )
        assert result.content["revision"] == 1
        assert PdfReader(manager.get(document_id).current_path).get_fields()["Name"]["/V"] == "Grace"
    finally:
        manager.close(document_id)
