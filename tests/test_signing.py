"""Guard the boundaries of the two Windows signing requests."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from aircontrol import PRODUCT


ROOT = Path(__file__).resolve().parents[1]
NS = "{http://signpath.io/artifact-configuration/v1}"


@pytest.mark.parametrize("slug,filename", [
    ("app", "KAASHIFY-AirControl.exe"),
    ("installer", "KAASHIFY-AirControl-Setup.exe"),
])
def test_signpath_only_signs_one_versioned_executable(slug, filename):
    config = ET.parse(ROOT / "packaging" / "signpath" / f"{slug}.xml").getroot()
    assert config.tag == NS + "artifact-configuration"
    assert config.find(f"{NS}parameters/{NS}parameter").attrib == {"name": "version", "required": "true"}
    archive = config.find(NS + "zip-file")
    (binary,) = archive
    assert binary.tag == NS + "pe-file"
    assert binary.attrib == {
        "path": filename, "product-name": PRODUCT, "company-name": "KAASHIFY",
        "product-version": "${version}", "file-version": "${version}",
    }
    assert list(config.iter(NS + "authenticode-sign")) == [binary.find(NS + "authenticode-sign")]
