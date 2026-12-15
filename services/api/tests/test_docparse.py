import hashlib
import json
import os
from contextlib import nullcontext
from os.path import basename, dirname, join, realpath

import pytest

from owl.configs import CACHE, ENV_CONFIG
from owl.docparse import DoclingLoader, GeneralDocLoader
from owl.utils.exceptions import BadInputError
from owl.utils.test import get_file_map

TEST_FILE_DIR = join(dirname(realpath(__file__)), "files")
FILES = get_file_map(TEST_FILE_DIR)

GT_FILE_DIR = join(dirname(realpath(__file__)), "docling_ground_truth")
GT_FILES = get_file_map(GT_FILE_DIR)


def get_canonical_json_hash(data: dict) -> str:
    """
    Calculates a SHA256 hash of a dictionary after canonical JSON serialization.
    Ensures keys are sorted and spacing is compact for consistent hashing.
    """
    if not isinstance(data, dict):
        # If data is not a dict (e.g., an error string or None from .get("document", {})),
        # we still need a consistent way to hash it. Converting to string is a simple way.
        # However, for this test, 'document' should ideally always be a dict or an empty dict.
        # If it can be None or other types, this part might need more specific handling
        # based on expected behavior.
        stable_representation = str(data)
    else:
        # sort_keys=True: Essential for canonical form.
        # separators=(',', ':'): Creates the most compact JSON, removing unnecessary whitespace.
        stable_representation = json.dumps(data, sort_keys=True, separators=(",", ":"))

    json_bytes = stable_representation.encode("utf-8")
    return hashlib.sha256(json_bytes).hexdigest()


@pytest.mark.timeout(180)
@pytest.mark.parametrize(
    "doc_path",
    [
        FILES["GitHub 表单架构语法 - GitHub 文档.pdf"],
        FILES["(2017.06.30) NMT in Linear Time (ByteNet).pptx"],
        FILES["Claims Form.xlsx"],
    ],
    ids=lambda x: basename(x),
)
async def test_convert_pdf_document_to_markdown(doc_path: str):
    """
    Test the conversion of various document types to markdown.
    """
    loader = DoclingLoader(
        request_id="test_request",
        docling_serve_url="http://localhost:5001",
        page_break_placeholder="=====Page===Break=====",
    )
    with open(doc_path, "rb") as f:
        doc_content_bytes = f.read()

    api_response_data = await loader._parse_document(basename(doc_path), doc_content_bytes)

    api_document_content = api_response_data.get("document", {})

    # Sanity check on md_content from the API response
    md_content_from_api = api_document_content.get("md_content", "")
    assert isinstance(md_content_from_api, str)

    # --- Ground Truth Comparison ---
    gt_file_path = GT_FILES[f"{os.path.splitext(basename(doc_path))[0]}.json"]

    with open(gt_file_path, "r", encoding="utf-8") as f_gt:
        expected_document_content = json.load(f_gt).get("document", {})

    api_content_hash = get_canonical_json_hash(api_document_content)
    gt_content_hash = get_canonical_json_hash(expected_document_content)

    assert api_content_hash == gt_content_hash, (
        f"Hash mismatch for the 'document' content of '{basename(doc_path)}'.\n"
        f"API Hash: {api_content_hash}\n"
        f"GT Hash : {gt_content_hash}\n"
        f"API 'document' part:\n{json.dumps(api_document_content, sort_keys=True, indent=2, ensure_ascii=False)}\n"
        f"Expected 'document' part (from {basename(gt_file_path)}):\n{json.dumps(expected_document_content, sort_keys=True, indent=2, ensure_ascii=False)}"
    )


@pytest.mark.parametrize("extension", ["json", "jsonl"])
async def test_json_document_chunks(extension, monkeypatch):
    """Ensures uploaded JSON records retain readable Unicode and reject invalid values."""
    monkeypatch.setattr(ENV_CONFIG, "document_loader_cache_ttl_sec", 0)
    monkeypatch.setattr(CACHE, "alock", lambda *args, **kwargs: nullcontext())
    loader = GeneralDocLoader()
    name = f"upload.{extension}"
    records = ['{"name":"雨"}']
    if extension == "jsonl":
        records.append('{"name":"sun"}')
    chunks = await loader.load_document_chunks(name, "\n".join(records).encode())
    assert [chunk.text for chunk in chunks] == [
        json.dumps(json.loads(row), ensure_ascii=False, indent=2) for row in records
    ]
    for invalid in (b'{"name":NaN}', rb'{"name":"\ud800"}', b'{"amounts":[1e400]}'):
        with pytest.raises(BadInputError):
            await loader.load_document_chunks(name, invalid)
        if extension == "json":
            with pytest.raises(BadInputError):
                await loader.load_document(name, invalid)
