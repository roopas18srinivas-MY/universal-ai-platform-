"""Gemini-compatibility tests for the Knowledge Graph transport schema."""

import json
import unittest

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.schemas.knowledge_graph import (
    ExtractedEntity,
    ExtractedRelationship,
    GeminiExtractedEntity,
    GeminiExtractedRelationship,
    GeminiKnowledgeGraphExtraction,
    KnowledgeGraphExtraction,
)


def _find_keys(node, key, path="$"):
    hits = []
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key:
                hits.append(f"{path}.{name}")
            hits.extend(_find_keys(value, key, f"{path}.{name}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            hits.extend(_find_keys(value, key, f"{path}[{index}]"))
    return hits

SIZE_KEYWORDS = {
    "minLength", "maxLength", "minItems", "maxItems", "pattern", "format",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "enum", "const", "default",
}


def _collect_values(node, key):
    values = []
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key:
                values.append(value)
            values.extend(_collect_values(value, key))
    elif isinstance(node, list):
        for value in node:
            values.extend(_collect_values(value, key))
    return values


def _edge(**overrides):
    data = {
        "source": "Ada Lovelace",
        "target": "Charles Babbage",
        "relationship": "collaborated with",
        "description": "Ada collaborated with Charles.",
        "source_text": "Ada collaborated with Charles.",
    }
    data.update(overrides)
    return data

def _entity(name="Ada Lovelace", properties=None, **extra):
    data = {"name": name, "entity_type": "Person", "source_text": "Ada Lovelace"}
    if properties is not None:
        data["properties"] = [{"key": k, "value": v} for k, v in properties]
    data.update(extra)
    return data


def _convert(properties):
    transport = GeminiKnowledgeGraphExtraction.model_validate(
        {"nodes": [_entity(properties=properties)], "edges": []}
    )
    return transport.to_internal().nodes[0].properties


class SchemaCompatibilityTests(unittest.TestCase):
    def test_transport_schema_has_no_additional_properties(self):
        for mode in ("validation", "serialization"):
            schema = GeminiKnowledgeGraphExtraction.model_json_schema(mode=mode)
            self.assertEqual(_find_keys(schema, "additionalProperties"), [], mode)

    def test_scan_helper_detects_the_internal_schema_problem(self):
        # Control: guards against the scan passing vacuously.
        schema = KnowledgeGraphExtraction.model_json_schema()
        self.assertTrue(_find_keys(schema, "additionalProperties"))

    def test_transport_models_still_forbid_extra_fields(self):
        with self.assertRaises(ValidationError):
            GeminiKnowledgeGraphExtraction.model_validate({"nodes": [], "extra": 1})
        with self.assertRaises(ValidationError):
            GeminiKnowledgeGraphExtraction.model_validate(
                {"nodes": [_entity(unexpected="x")]}
            )
        with self.assertRaises(ValidationError):
            GeminiKnowledgeGraphExtraction.model_validate(
                {"nodes": [_entity(properties=[("a", "b")])]}
                | {"nodes": [{**_entity(), "properties": [{"key": "a", "value": "b", "x": 1}]}]}
            )
        relationship = {
            "source": "A", "target": "B", "relationship": "r",
            "description": "d", "source_text": "s",
        }
        GeminiExtractedRelationship.model_validate(relationship)
        with self.assertRaises(ValidationError):
            GeminiExtractedRelationship.model_validate({**relationship, "x": 1})

        def test_transport_schema_has_no_size_constraints(self):
            for mode in ("validation", "serialization"):
                schema = GeminiKnowledgeGraphExtraction.model_json_schema(mode=mode)
                for keyword in sorted(SIZE_KEYWORDS):
                    self.assertEqual(_find_keys(schema, keyword), [], f"{mode}: {keyword}")

    def test_internal_schema_still_has_its_limits(self):
        schema = KnowledgeGraphExtraction.model_json_schema()
        self.assertEqual(
            set(_collect_values(schema, "maxLength")), {80, 100, 255, 500, 2000}
        )
        self.assertEqual(set(_collect_values(schema, "maxItems")), {200, 500})
        self.assertIn(1, _collect_values(schema, "minLength"))

    def test_transport_fields_match_internal_models(self):
        self.assertEqual(
            set(GeminiExtractedEntity.model_fields), set(ExtractedEntity.model_fields)
        )
        self.assertEqual(
            set(GeminiExtractedRelationship.model_fields),
            set(ExtractedRelationship.model_fields),
        )
        self.assertEqual(
            set(GeminiKnowledgeGraphExtraction.model_fields),
            set(KnowledgeGraphExtraction.model_fields),
        )

    def test_transport_schema_structure_is_flat_and_minimal(self):
        schema = GeminiKnowledgeGraphExtraction.model_json_schema()
        defs = schema["$defs"]
        self.assertEqual(
            set(defs),
            {"GeminiEntityProperty", "GeminiExtractedEntity", "GeminiExtractedRelationship"},
        )
        self.assertEqual(
            defs["GeminiEntityProperty"]["properties"].keys(), {"key", "value"}
        )
        properties = defs["GeminiExtractedEntity"]["properties"]["properties"]
        self.assertEqual(properties["type"], "array")
        self.assertEqual(properties["items"], {"$ref": "#/$defs/GeminiEntityProperty"})


    def test_sdk_accepts_transport_schema_offline(self):
        """Runs the SDK's real schema conversion without any real request.

        The only network attempt is to loopback port 9 with a dummy key; the
        SDK converts the schema before sending, so a ValueError means rejection.
        """
        client = genai.Client(
            api_key="dummy-not-a-real-key",
            vertexai=False,
            http_options=types.HttpOptions(base_url="http://127.0.0.1:9", timeout=2000),
        )
        try:
            client.models.generate_content(
                model="gemini-2.5-flash",
                contents="schema check",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=GeminiKnowledgeGraphExtraction,
                ),
            )
        except ValueError as exc:
            self.fail(f"SDK rejected the Gemini transport schema: {exc}")
        except Exception:
            pass  # Conversion succeeded; the loopback request failed as expected.


class ConversionTests(unittest.TestCase):
    def test_parses_gemini_json_and_converts_to_internal_models(self):
        payload = {
            "nodes": [
                _entity(properties=[("occupation", "mathematician")]),
                _entity(name="Charles Babbage", source_text="Charles Babbage"),
            ],
            "edges": [
                {
                    "source": "Ada Lovelace",
                    "target": "Charles Babbage",
                    "relationship": "collaborated with",
                    "description": "Ada collaborated with Charles.",
                    "source_text": "Ada collaborated with Charles.",
                }
            ],
        }
        transport = GeminiKnowledgeGraphExtraction.model_validate_json(json.dumps(payload))
        internal = transport.to_internal()
        self.assertIsInstance(internal, KnowledgeGraphExtraction)
        self.assertEqual(internal.nodes[0].properties, {"occupation": "mathematician"})
        self.assertEqual(internal.nodes[1].properties, {})  # properties omitted
        self.assertEqual(internal.nodes[1].name, "Charles Babbage")

    def test_relationship_fields_are_preserved_as_internal_type(self):
        data = {
            "source": "Ada Lovelace",
            "target": "Charles Babbage",
            "relationship": "collaborated with",
            "description": "Ada collaborated with Charles.",
            "source_text": "Ada collaborated with Charles.",
        }
        internal = GeminiKnowledgeGraphExtraction.model_validate(
            {"nodes": [], "edges": [data]}
        ).to_internal()
        edge = internal.edges[0]
        self.assertIs(type(edge), ExtractedRelationship)
        self.assertEqual(edge.model_dump(), data)

    def test_first_duplicate_key_wins_and_order_is_preserved(self):
        result = _convert([("b", "1"), ("a", "2"), ("b", "3")])
        self.assertEqual(result, {"b": "1", "a": "2"})
        self.assertEqual(list(result), ["b", "a"])

    def test_keys_are_case_sensitive(self):
        self.assertEqual(
            _convert([("Role", "x"), ("role", "y")]), {"Role": "x", "role": "y"}
        )

    def test_keys_differing_only_by_whitespace_collide_first_wins(self):
        self.assertEqual(_convert([(" a", "1"), ("a ", "2")]), {"a": "1"})

    def test_whitespace_handling_matches_existing_model(self):
        raw = {"  key ": "  value  "}
        expected = ExtractedEntity(
            name="n", entity_type="t", properties=raw, source_text="s"
        ).properties
        self.assertEqual(_convert(list(raw.items())), expected)

    def test_empty_keys_and_values_are_preserved(self):
        raw = {"": "x", "k": ""}
        ExtractedEntity(  # existing validation must allow it, else this test is moot
            name="n", entity_type="t", properties=raw, source_text="s"
        )
        self.assertEqual(_convert(list(raw.items())), raw)

    def test_over_limit_output_passes_transport_but_is_rejected_by_to_internal(self):
        cases = {
            "name too long": {"nodes": [_entity(name="x" * 256)]},
            "name empty": {"nodes": [_entity(name="")]},
            "name whitespace only": {"nodes": [_entity(name="   ")]},
            "entity_type too long": {"nodes": [_entity(entity_type="t" * 81)]},
            "entity source_text too long": {"nodes": [_entity(source_text="s" * 2001)]},
            "entity source_text empty": {"nodes": [_entity(source_text="")]},
            "201 nodes": {"nodes": [_entity() for _ in range(201)]},
            "edge source too long": {"edges": [_edge(source="x" * 256)]},
            "edge target too long": {"edges": [_edge(target="x" * 256)]},
            "edge relationship too long": {"edges": [_edge(relationship="r" * 101)]},
            "edge description too long": {"edges": [_edge(description="d" * 501)]},
            "edge source_text too long": {"edges": [_edge(source_text="s" * 2001)]},
            "edge description empty": {"edges": [_edge(description="")]},
            "501 edges": {"edges": [_edge() for _ in range(501)]},
        }
        for label, payload in cases.items():
            with self.subTest(label):
                transport = GeminiKnowledgeGraphExtraction.model_validate(payload)
                with self.assertRaises(ValidationError):
                    transport.to_internal()

    def test_values_exactly_at_the_limits_are_still_accepted(self):
        transport = GeminiKnowledgeGraphExtraction.model_validate(
            {
                "nodes": [
                    _entity(
                        name="n" * 255,
                        entity_type="t" * 80,
                        source_text="s" * 2000,
                    )
                ]
                + [_entity() for _ in range(199)],
                "edges": [
                    _edge(
                        source="a" * 255,
                        target="b" * 255,
                        relationship="r" * 100,
                        description="d" * 500,
                        source_text="s" * 2000,
                    )
                ]
                + [_edge() for _ in range(499)],
            }
        )
        internal = transport.to_internal()
        self.assertEqual(len(internal.nodes), 200)
        self.assertEqual(len(internal.edges), 500)

if __name__ == "__main__":
    unittest.main()
