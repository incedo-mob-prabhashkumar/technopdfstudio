"""Bounded AcroForm inspection and filling for standard, non-scripted forms."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DecodedStreamObject,
    DictionaryObject,
    IndirectObject,
    NameObject,
    NumberObject,
    RectangleObject,
    TextStringObject,
)

from technopdf.pdf.operations import (
    OperationResult,
    UnsupportedDocumentError,
    _approved_path,
    _has_signatures,
    _open_reader,
    publish_pdf_writer,
)

MAX_FORM_FIELDS = 1000
MAX_FORM_FIELD_NAME_LENGTH = 256
MAX_FORM_FIELD_VALUE_LENGTH = 4096
MAX_FORM_WIDGETS = 10_000
MAX_CREATED_FORM_FIELDS = 20
MAX_FORM_CHOICES = 100
_SAFE_RADIO_OPTION = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def list_form_fields(source: Path, *, approved_read_roots: Sequence[Path]) -> tuple[dict[str, Any], ...]:
    """Return supported and unsupported field metadata without changing the PDF."""
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    return _inspect_form_fields(reader)


def fill_form_fields(
    source: Path,
    destination: Path,
    fields: Mapping[str, str | bool],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Fill selected fields, retaining the AcroForm tree and page widgets."""
    if not fields or len(fields) > MAX_FORM_FIELDS:
        raise ValueError(f"select between 1 and {MAX_FORM_FIELDS} form fields to fill")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    field_info = _inspect_form_fields(reader)
    by_name = {item["name"]: item for item in field_info}
    normalized: dict[str, str] = {}
    for name, value in fields.items():
        if not isinstance(name, str) or not 1 <= len(name) <= MAX_FORM_FIELD_NAME_LENGTH:
            raise ValueError("form field names must be between 1 and 256 characters")
        item = by_name.get(name)
        if item is None:
            raise ValueError(f"form field {name!r} does not exist")
        if not item["supported"]:
            raise UnsupportedDocumentError(f"form field {name!r} uses an unsupported field type or feature")
        if item["read_only"]:
            raise ValueError(f"form field {name!r} is read-only")
        if item["type"] == "checkbox":
            if not isinstance(value, bool):
                raise ValueError(f"checkbox field {name!r} requires a boolean value")
            options = item["options"]
            selected = next((option for option in options if option != "Off"), None)
            if value and selected is None:
                raise UnsupportedDocumentError(f"checkbox field {name!r} has no usable checked appearance")
            normalized[name] = f"/{selected}" if value else "/Off"
            continue
        if not isinstance(value, str) or len(value) > MAX_FORM_FIELD_VALUE_LENGTH:
            raise ValueError(f"form field {name!r} requires text of at most {MAX_FORM_FIELD_VALUE_LENGTH} characters")
        if item["type"] in {"radio", "dropdown"} and value not in item["options"]:
            raise ValueError(f"form field {name!r} must match one of its available choices")
        if item["type"] == "text" and item["max_length"] is not None and len(value) > item["max_length"]:
            raise ValueError(f"form field {name!r} allows at most {item['max_length']} characters")
        normalized[name] = f"/{value}" if item["type"] == "radio" else value

    writer = PdfWriter()
    try:
        writer.clone_document_from_reader(reader)
        writer.update_page_form_field_values(None, normalized, auto_regenerate=False)
        writer_fields = writer.get_fields() or {}
        for name, value in normalized.items():
            if by_name[name]["type"] == "radio":
                writer_field = writer_fields[name]
                writer_field = writer_field.get_object() if hasattr(writer_field, "get_object") else writer_field
                writer_field[NameObject("/V")] = NameObject(f"/{value}")
    except Exception as exc:
        raise UnsupportedDocumentError("AcroForm values could not be applied safely") from exc
    return publish_pdf_writer(writer, destination, (source,), approved_write_roots, overwrite=overwrite)


def create_form_fields(
    source: Path,
    destination: Path,
    fields: Sequence[Mapping[str, Any]],
    *,
    approved_read_roots: Sequence[Path],
    approved_write_roots: Sequence[Path],
    overwrite: bool = False,
) -> OperationResult:
    """Add bounded text, checkbox, dropdown, and radio widgets to PDF pages."""
    if not fields or len(fields) > MAX_CREATED_FORM_FIELDS:
        raise ValueError(f"create between 1 and {MAX_CREATED_FORM_FIELDS} form fields per command")
    source = _approved_path(source, approved_read_roots, must_exist=True)
    reader = _open_reader(source)
    existing = _inspect_form_fields(reader, require_fields=False)
    existing_names = {item["name"] for item in existing}
    normalized: list[dict[str, Any]] = []
    requested_names: set[str] = set()
    for definition in fields:
        field = _validate_new_field(definition, len(reader.pages))
        name = field["name"]
        if name in existing_names or name in requested_names:
            raise ValueError(f"form field name {name!r} already exists")
        requested_names.add(name)
        page = reader.pages[field["page_number"] - 1]
        if int(page.get("/Rotate", 0)) % 360:
            raise UnsupportedDocumentError("Form field placement requires pages with zero rotation")
        crop = page.get("/CropBox")
        if crop is not None and tuple(float(value) for value in crop) != tuple(float(value) for value in page.mediabox):
            raise UnsupportedDocumentError("Form field placement does not support a non-default CropBox")
        x, y = field["x"], field["y"]
        width, height = field["width"], field["height"]
        if x + width > float(page.mediabox.width) or y + height > float(page.mediabox.height):
            raise ValueError(f"form field {name!r} falls outside page {field['page_number']}")
        if field["type"] == "radio":
            block_height = height * len(field["options"]) + 5 * (len(field["options"]) - 1)
            if y - (block_height - height) < 0:
                raise ValueError(f"radio group {name!r} falls outside page {field['page_number']}")
        normalized.append(field)

    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    acro_ref = writer._root_object.get("/AcroForm")
    acro = acro_ref.get_object() if acro_ref is not None else None
    if not isinstance(acro, DictionaryObject):
        acro = DictionaryObject()
        acro[NameObject("/Fields")] = ArrayObject()
        writer._root_object[NameObject("/AcroForm")] = writer._add_object(acro)
    raw_fields = acro.get("/Fields")
    field_array = raw_fields.get_object() if raw_fields is not None else None
    if not isinstance(field_array, ArrayObject):
        raise UnsupportedDocumentError("AcroForm field tree is malformed")
    _ensure_helvetica_form_resources(writer, acro)

    defaults: dict[str, str] = {}
    for field in normalized:
        page = writer.pages[field["page_number"] - 1]
        kind, name = field["type"], field["name"]
        rect = (field["x"], field["y"], field["x"] + field["width"], field["y"] + field["height"])
        if kind == "radio":
            parent = DictionaryObject(
                {
                    NameObject("/FT"): NameObject("/Btn"),
                    NameObject("/T"): TextStringObject(name),
                    NameObject("/Ff"): NumberObject(32768 | (2 if field["required"] else 0)),
                    NameObject("/Kids"): ArrayObject(),
                }
            )
            parent_ref = writer._add_object(parent)
            field_array.append(parent_ref)
            widgets = parent["/Kids"]
            if not isinstance(widgets, ArrayObject):
                raise UnsupportedDocumentError("New radio group has a malformed widget array")
            for index, option in enumerate(field["options"]):
                option_rect = RectangleObject(
                    (
                        rect[0],
                        rect[1] - index * (field["height"] + 5),
                        rect[0] + field["width"],
                        rect[1] - index * (field["height"] + 5) + field["height"],
                    )
                )
                widget = DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Annot"),
                        NameObject("/Subtype"): NameObject("/Widget"),
                        NameObject("/Parent"): parent_ref,
                        NameObject("/Rect"): option_rect,
                        NameObject("/F"): NumberObject(4),
                        NameObject("/AP"): DictionaryObject(
                            {
                                NameObject("/N"): DictionaryObject(
                                    {
                                        NameObject("/Off"): _checkbox_appearance(
                                            writer, field["width"], field["height"], False
                                        ),
                                        NameObject(f"/{option}"): _checkbox_appearance(
                                            writer, field["width"], field["height"], True
                                        ),
                                    }
                                )
                            }
                        ),
                    }
                )
                widget_ref = writer._add_object(widget)
                widgets.append(widget_ref)
                _append_page_widget(page, widget_ref)
            if field["default_value"] is not None:
                defaults[name] = f"/{field['default_value']}"
            continue

        flags = (2 if field["required"] else 0) | (4096 if kind == "text" and field["multiline"] else 0)
        if kind == "dropdown":
            flags |= 131072
        field_dictionary = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Widget"),
                NameObject("/FT"): NameObject({"text": "/Tx", "checkbox": "/Btn", "dropdown": "/Ch"}[kind]),
                NameObject("/T"): TextStringObject(name),
                NameObject("/Rect"): RectangleObject(rect),
                NameObject("/F"): NumberObject(4),
                NameObject("/Ff"): NumberObject(flags),
                NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
            }
        )
        if kind == "dropdown":
            field_dictionary[NameObject("/Opt")] = ArrayObject(TextStringObject(option) for option in field["options"])
        if kind == "checkbox":
            field_dictionary[NameObject("/AP")] = DictionaryObject(
                {
                    NameObject("/N"): DictionaryObject(
                        {
                            NameObject("/Off"): _checkbox_appearance(writer, field["width"], field["height"], False),
                            NameObject("/Yes"): _checkbox_appearance(writer, field["width"], field["height"], True),
                        }
                    )
                }
            )
        reference = writer._add_object(field_dictionary)
        field_array.append(reference)
        _append_page_widget(page, reference)
        default = field["default_value"]
        if kind == "text" and isinstance(default, str) and default:
            defaults[name] = default
        elif kind == "checkbox" and default is True:
            defaults[name] = "/Yes"
        elif kind == "dropdown" and isinstance(default, str):
            defaults[name] = default

    if defaults:
        try:
            writer.update_page_form_field_values(None, defaults, auto_regenerate=False)
            writer_fields = writer.get_fields() or {}
            for field in normalized:
                if field["type"] == "radio" and field["default_value"] is not None:
                    writer_field = writer_fields[field["name"]]
                    writer_field = writer_field.get_object() if hasattr(writer_field, "get_object") else writer_field
                    writer_field[NameObject("/V")] = NameObject(f"/{field['default_value']}")
        except Exception as exc:
            raise UnsupportedDocumentError("New form field appearances could not be generated") from exc
    return publish_pdf_writer(writer, destination, (source,), approved_write_roots, overwrite=overwrite)


def _inspect_form_fields(reader: PdfReader, *, require_fields: bool = True) -> tuple[dict[str, Any], ...]:
    """Reject active/unsafe form behavior and report only bounded widget fields."""
    if _has_signatures(reader):
        raise UnsupportedDocumentError("Signed PDFs and signature fields cannot be rewritten")
    root_ref = reader.trailer.get("/Root")
    root = root_ref.get_object() if root_ref is not None else None
    if not isinstance(root, DictionaryObject):
        raise UnsupportedDocumentError("PDF catalog is malformed")
    if any(root.get(key) is not None for key in ("/OpenAction", "/AA")):
        raise UnsupportedDocumentError("PDF open actions and additional actions are not supported")
    names_ref = root.get("/Names")
    names = names_ref.get_object() if names_ref is not None else None
    if isinstance(names, DictionaryObject) and names.get("/JavaScript") is not None:
        raise UnsupportedDocumentError("PDFs with embedded JavaScript are not supported")
    acro_ref = root.get("/AcroForm")
    acro = acro_ref.get_object() if acro_ref is not None else None
    if not isinstance(acro, DictionaryObject):
        if require_fields:
            raise UnsupportedDocumentError("No fillable AcroForm fields were found in this PDF")
        acro = DictionaryObject()
    if acro.get("/XFA") is not None:
        raise UnsupportedDocumentError("XFA forms are not supported; standard AcroForms are required")
    if acro.get("/CO") or acro.get("/AA") is not None:
        raise UnsupportedDocumentError("Calculated or scripted AcroForm behavior is not supported")
    raw_fields = acro.get("/Fields")
    fields_array = raw_fields.get_object() if raw_fields is not None else None
    if fields_array is None and not require_fields:
        fields_array = ArrayObject()
    if not isinstance(fields_array, ArrayObject) or (require_fields and not fields_array):
        raise UnsupportedDocumentError("No fillable AcroForm fields were found in this PDF")

    try:
        fields = reader.get_fields() or {}
    except Exception as exc:
        raise UnsupportedDocumentError("AcroForm field tree could not be read") from exc
    if not isinstance(fields, dict) or len(fields) > MAX_FORM_FIELDS:
        raise UnsupportedDocumentError(f"AcroForm field count exceeds the {MAX_FORM_FIELDS} field limit")
    widget_count = 0
    for page in reader.pages:
        if page.get("/AA") is not None:
            raise UnsupportedDocumentError("Page additional actions are not supported with form filling")
        annots_ref = page.get("/Annots")
        annots = annots_ref.get_object() if annots_ref is not None else ()
        if not isinstance(annots, (ArrayObject, tuple, list)):
            raise UnsupportedDocumentError("Page annotations are malformed")
        for reference in annots:
            annotation = reference.get_object()
            if not isinstance(annotation, DictionaryObject):
                raise UnsupportedDocumentError("Page annotation is malformed")
            if annotation.get("/Subtype") != "/Widget":
                raise UnsupportedDocumentError("Only AcroForm widget annotations are supported")
            if any(annotation.get(key) is not None for key in ("/A", "/AA", "/JS")):
                raise UnsupportedDocumentError("Form widget actions and scripts are not supported")
            widget_count += 1
            if widget_count > MAX_FORM_WIDGETS:
                raise UnsupportedDocumentError(f"AcroForm widget count exceeds the {MAX_FORM_WIDGETS} widget limit")

    result: list[dict[str, Any]] = []
    for name, raw in fields.items():
        if not isinstance(name, str) or not 1 <= len(name) <= MAX_FORM_FIELD_NAME_LENGTH:
            raise UnsupportedDocumentError("AcroForm contains an empty or overlong field name")
        field = raw.get_object() if hasattr(raw, "get_object") else raw
        if not isinstance(field, DictionaryObject):
            raise UnsupportedDocumentError("AcroForm contains a malformed field")
        if any(field.get(key) is not None for key in ("/A", "/AA", "/JS", "/RV")):
            raise UnsupportedDocumentError("Field actions, scripts, and rich text are not supported")
        field_type = str(field.get("/FT", ""))
        flags = _integer(field.get("/Ff", 0), name)
        read_only = bool(flags & 1)
        required = bool(flags & 2)
        value = _field_value(field.get("/V"))
        options: list[str] = []
        max_length: int | None = None
        supported = True
        reason: str | None = None

        if field_type == "/Tx":
            if flags & (8192 | 1048576 | 33554432):  # password, file-select, rich-text
                supported, reason = False, "password, file-select, and rich-text inputs are not supported"
            else:
                type_name = "text"
                raw_max = field.get("/MaxLen")
                if raw_max is not None:
                    max_length = _integer(raw_max, name)
                    if not 0 <= max_length <= MAX_FORM_FIELD_VALUE_LENGTH:
                        supported, reason = False, "field maximum length exceeds the supported bound"
        elif field_type == "/Ch":
            if flags & (262144 | 2097152) or not flags & 131072:  # editable, multi-select, or list box
                supported, reason = False, "editable, multi-select, and list choice fields are not supported"
            else:
                type_name = "dropdown"
                raw_options = field.get("/Opt", [])
                if not isinstance(raw_options, (ArrayObject, list, tuple)):
                    supported, reason = False, "dropdown options are malformed"
                else:
                    options = [_choice_value(option, name) for option in raw_options]
        elif field_type == "/Btn":
            if flags & 65536:  # pushbutton
                supported, reason = False, "pushbuttons are not fillable value fields"
            elif flags & 32768:
                type_name = "radio"
                options = _widget_states(reader, name)
                if not options:
                    supported, reason = False, "radio options could not be determined safely"
            else:
                type_name = "checkbox"
                options = _widget_states(reader, name)
                if not options:
                    supported, reason = False, "checkbox appearance states could not be determined safely"
        else:
            type_name = "unsupported"
            supported, reason = False, "only text, checkbox, radio, and dropdown fields are supported"

        if not supported:
            type_name = str(field_type.removeprefix("/") or "unknown").lower()
        result.append(
            {
                "name": name,
                "type": type_name,
                "value": value,
                "options": options,
                "read_only": read_only,
                "required": required,
                "supported": supported,
                "unsupported_reason": reason,
                "max_length": max_length,
            }
        )
    return tuple(result)


def _validate_new_field(value: Mapping[str, Any], page_count: int) -> dict[str, Any]:
    kind = value.get("type")
    if kind not in {"text", "checkbox", "dropdown", "radio"}:
        raise ValueError("form field type must be text, checkbox, dropdown, or radio")
    name = value.get("name")
    if (
        not isinstance(name, str)
        or not 1 <= len(name) <= MAX_FORM_FIELD_NAME_LENGTH
        or "." in name
        or any(ord(char) < 0x20 for char in name)
    ):
        raise ValueError("form field name must be 1–256 printable characters without periods")
    page_number = value.get("page_number")
    if isinstance(page_number, bool) or not isinstance(page_number, int) or not 1 <= page_number <= page_count:
        raise ValueError(f"form field {name!r} page number must be between 1 and {page_count}")
    coordinates = {key: value.get(key) for key in ("x", "y", "width", "height")}
    if any(
        isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item)
        for item in coordinates.values()
    ):
        raise ValueError(f"form field {name!r} requires finite x, y, width, and height coordinates")
    x, y, width, height = (float(cast(float, coordinates[key])) for key in ("x", "y", "width", "height"))
    if x < 0 or y < 0 or width <= 0 or height <= 0:
        raise ValueError(f"form field {name!r} has invalid position or dimensions")
    options_value = value.get("options", [])
    if not isinstance(options_value, (list, tuple)) or len(options_value) > MAX_FORM_CHOICES:
        raise ValueError(f"form field {name!r} supports at most {MAX_FORM_CHOICES} choices")
    options = list(options_value)
    if any(not isinstance(option, str) or not option or len(option) > 128 for option in options):
        raise ValueError(f"form field {name!r} choices must be non-empty text up to 128 characters")
    if len(set(options)) != len(options):
        raise ValueError(f"form field {name!r} choices must be unique")
    if kind in {"dropdown", "radio"} and not options:
        raise ValueError(f"form field {name!r} requires at least one choice")
    if kind == "radio" and any(not _SAFE_RADIO_OPTION.fullmatch(option) for option in options):
        raise ValueError("radio choices may use only letters, digits, hyphens, and underscores")
    default = value.get("default_value")
    if kind == "checkbox" and default is not None and not isinstance(default, bool):
        raise ValueError(f"checkbox field {name!r} default must be true or false")
    if kind != "checkbox" and default is not None and not isinstance(default, str):
        raise ValueError(f"form field {name!r} default value must be text")
    if kind in {"dropdown", "radio"} and default is not None and default not in options:
        raise ValueError(f"form field {name!r} default must match one of its choices")
    if isinstance(default, str) and len(default) > MAX_FORM_FIELD_VALUE_LENGTH:
        raise ValueError(f"form field {name!r} default exceeds the supported character limit")
    multiline = value.get("multiline", False)
    required = value.get("required", False)
    if not isinstance(multiline, bool) or not isinstance(required, bool):
        raise ValueError(f"form field {name!r} flags must be boolean")
    if kind != "text" and multiline:
        raise ValueError("multiline is available only for text fields")
    return {
        "type": kind,
        "name": name,
        "page_number": page_number,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "options": options,
        "default_value": default,
        "multiline": multiline,
        "required": required,
    }


def _ensure_helvetica_form_resources(writer: PdfWriter, acro: DictionaryObject) -> None:
    resources_ref = acro.get("/DR")
    resources = resources_ref.get_object() if resources_ref is not None else None
    if not isinstance(resources, DictionaryObject):
        resources = DictionaryObject()
        acro[NameObject("/DR")] = resources
    fonts_ref = resources.get("/Font")
    fonts = fonts_ref.get_object() if fonts_ref is not None else None
    if not isinstance(fonts, DictionaryObject):
        fonts = DictionaryObject()
        resources[NameObject("/Font")] = fonts
    if fonts.get("/Helv") is None:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
            }
        )
        fonts[NameObject("/Helv")] = writer._add_object(font)
    if acro.get("/DA") is None:
        acro[NameObject("/DA")] = TextStringObject("/Helv 10 Tf 0 g")
    acro[NameObject("/NeedAppearances")] = BooleanObject(False)


def _checkbox_appearance(writer: PdfWriter, width: float, height: float, checked: bool) -> object:
    stream = DecodedStreamObject()
    border = f"1 w 0.5 0.5 {max(width - 1, 0.5):.3f} {max(height - 1, 0.5):.3f} re S "
    mark = f"1 w 3 3 m {max(width - 3, 3):.3f} {max(height - 3, 3):.3f} l S " if checked else ""
    stream.set_data(f"q 0 G {border}{mark}Q".encode("ascii"))
    stream[NameObject("/Type")] = NameObject("/XObject")
    stream[NameObject("/Subtype")] = NameObject("/Form")
    stream[NameObject("/FormType")] = NumberObject(1)
    stream[NameObject("/BBox")] = RectangleObject((0, 0, width, height))
    stream[NameObject("/Resources")] = DictionaryObject()
    return writer._add_object(stream)


def _append_page_widget(page: Any, reference: object) -> None:
    raw_annots = page.get("/Annots")
    annots = raw_annots.get_object() if raw_annots is not None else None
    if annots is None:
        annots = ArrayObject()
        page[NameObject("/Annots")] = annots
    if not isinstance(annots, ArrayObject):
        raise UnsupportedDocumentError("Page annotation array is malformed")
    annots.append(reference)


def _widget_states(reader: PdfReader, field_name: str) -> list[str]:
    states: set[str] = set()
    for page in reader.pages:
        annots_ref = page.get("/Annots")
        if annots_ref is None:
            continue
        annots = annots_ref.get_object() if hasattr(annots_ref, "get_object") else annots_ref
        if not isinstance(annots, ArrayObject):
            raise UnsupportedDocumentError("Page annotations are malformed")
        for reference in annots:
            widget = reference.get_object()
            if widget.get("/Subtype") != "/Widget":
                continue
            parent_ref = widget.get("/Parent")
            parent = parent_ref.get_object() if parent_ref is not None else widget
            name = str(parent.get("/T", ""))
            if name != field_name.rsplit(".", 1)[-1] and _qualified_name(reader, parent) != field_name:
                continue
            ap_ref = widget.get("/AP")
            ap = ap_ref.get_object() if ap_ref is not None else None
            normal_ref = ap.get("/N") if isinstance(ap, DictionaryObject) else None
            normal = (
                normal_ref.get_object() if normal_ref is not None and hasattr(normal_ref, "get_object") else normal_ref
            )
            if isinstance(normal, DictionaryObject):
                states.update(str(key).removeprefix("/") for key in normal if str(key) != "/Off")
    return sorted(states)


def _qualified_name(reader: PdfReader, field: DictionaryObject) -> str:
    parts: list[str] = []
    current: DictionaryObject | None = field
    visited: set[tuple[int, int] | int] = set()
    while current is not None:
        reference = current.indirect_reference
        if isinstance(reference, IndirectObject):
            key: tuple[int, int] | int = (reference.idnum, reference.generation)
        else:
            key = id(current)
        if key in visited or len(visited) >= 64:
            raise UnsupportedDocumentError("AcroForm field parent tree is cyclic or too deep")
        visited.add(key)
        title = current.get("/T")
        if title is not None:
            parts.append(str(title))
        parent_ref = current.get("/Parent")
        current = parent_ref.get_object() if parent_ref is not None else None
    del reader
    return ".".join(reversed(parts))


def _choice_value(value: object, field_name: str) -> str:
    option = value.get_object() if hasattr(value, "get_object") else value
    if isinstance(option, (ArrayObject, list, tuple)):
        if not option:
            raise UnsupportedDocumentError(f"dropdown {field_name!r} contains an empty option")
        option = option[0]
    if not isinstance(option, str) or not option:
        raise UnsupportedDocumentError(f"dropdown {field_name!r} contains a malformed option")
    return option


def _field_value(value: object) -> str:
    if value is None:
        return ""
    raw = value.get_object() if hasattr(value, "get_object") else value
    return str(raw).removeprefix("/") if str(raw).startswith("/") else str(raw)


def _integer(value: object, field_name: str) -> int:
    raw = value.get_object() if hasattr(value, "get_object") else value
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise UnsupportedDocumentError(f"form field {field_name!r} has malformed flags or limits")
    return int(raw)
