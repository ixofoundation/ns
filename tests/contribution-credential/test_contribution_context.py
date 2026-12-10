"""Offline tests for the contribution certificate context (credentials/contribution/v1).

Signed contribution certificates name this context in @context, and verifiers load it from
w3id.org/ixo, so a published version must never change: its meaning is part of every certificate
already issued with it. Any change is a new v<n>.
"""
import base64
import hashlib
import json
from pathlib import Path
import unittest

from pyld import jsonld

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
VC_CONTEXT = "https://www.w3.org/ns/credentials/v2"
CONTEXT_URL = "https://w3id.org/ixo/credentials/contribution/v1"
CONTEXT_PATH = ROOT / "credentials/contribution/v1/index.jsonld"
IXO = "https://w3id.org/ixo/vocab/v1#"
ENTITIES = "https://w3id.org/ixo/protocol/entities/v1#"
PATHS = {
    VC_CONTEXT: ROOT / "tests/topic-recipe/contexts/credentials-v2.jsonld",
    CONTEXT_URL: CONTEXT_PATH,
}
# The published v1 bytes. Changing the file changes the meaning of every certificate issued with it.
PUBLISHED_SRI = "sha256-V5g5/OMgIjbZpSsNd4rV+N7xR819OS/7KT9rhY8ViH4="


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def loader(url, options=None):
    if url not in PATHS:
        raise ValueError("Unpinned remote context: " + url)
    return {"contextUrl": None, "documentUrl": url, "document": read(PATHS[url])}


def example():
    return read(HERE / "certificate.example.jsonld")


def sri(path):
    return "sha256-" + base64.b64encode(hashlib.sha256(path.read_bytes()).digest()).decode()


def keys(node, found):
    """Every JSON key used in a compacted document, nested ones included."""
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(key)
            keys(value, found)
    elif isinstance(node, list):
        for value in node:
            keys(value, found)
    return found


def iris(node, found):
    """Every property IRI in an expanded document."""
    if isinstance(node, dict):
        for key, value in node.items():
            if not key.startswith("@"):
                found.add(key)
            iris(value, found)
    elif isinstance(node, list):
        for value in node:
            iris(value, found)
    return found


class ContributionContextTests(unittest.TestCase):
    def test_published_bytes_are_unchanged(self):
        self.assertEqual(sri(CONTEXT_PATH), PUBLISHED_SRI, "v1 is published: put changes in a new version")

    def test_every_term_is_defined(self):
        """Nothing in the certificate is dropped by expansion (what JSON-LD safe mode rejects)."""
        doc = example()
        expanded = jsonld.expand(doc, {"documentLoader": loader})
        compacted = jsonld.compact(expanded, {"@context": doc["@context"]}, {"documentLoader": loader})
        self.assertEqual(keys(compacted, set()), keys(doc, set()))
        relative = [iri for iri in iris(expanded, set()) if "://" not in iri and not iri.startswith("urn:")]
        self.assertEqual(relative, [])

    def test_round_trip_is_lossless(self):
        """Expanding, compacting with the same contexts and expanding again gives the same graph."""
        doc = example()
        opts = {"documentLoader": loader}
        expanded = jsonld.expand(doc, opts)
        again = jsonld.expand(jsonld.compact(expanded, {"@context": doc["@context"]}, opts), opts)
        nquads = {"algorithm": "URDNA2015", "format": "application/n-quads", **opts}
        self.assertEqual(jsonld.normalize(again, nquads), jsonld.normalize(expanded, nquads))

    def test_contribution_terms_use_the_ixo_vocabulary(self):
        expanded = jsonld.expand(example(), {"documentLoader": loader})
        found = iris(expanded, set())
        for term in ["contribution", "workPackage", "commitment", "indicator", "totals", "evaluation", "reviewer", "evaluator"]:
            self.assertIn(IXO + term, found)
        self.assertIn(IXO + "ContributionCertificate", expanded[0]["@type"])

    def test_work_package_type_is_its_entity_type(self):
        """A Work Package is typed by its chain entity type split at "/": ["deed", "request"] or ["project"]."""
        expanded = jsonld.expand(example(), {"documentLoader": loader})
        subject = expanded[0]["https://www.w3.org/2018/credentials#credentialSubject"][0]
        packages = subject[IXO + "contribution"][0][IXO + "workPackage"]
        allowed = [{ENTITIES + "deed", ENTITIES + "deed/request"}, {ENTITIES + "project"}]
        for package in packages:
            self.assertIn(set(package["@type"]), allowed)
        doc = example()
        doc["credentialSubject"]["contribution"]["workPackage"][0]["type"] = ["deed", "request"]
        expanded = jsonld.expand(doc, {"documentLoader": loader})
        package = expanded[0]["https://www.w3.org/2018/credentials#credentialSubject"][0][IXO + "contribution"][0][IXO + "workPackage"][0]
        self.assertEqual(set(package["@type"]), allowed[0])


if __name__ == "__main__":
    unittest.main()
