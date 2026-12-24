"""`Theorem`, the first node class of the plugin `Isabelle_Std`
(node_classes/THEOREM.md): a fact stated and admitted, never proved in
the tree — a `Proof_Obligation` (COMMON.md §3), whose evaluation opens
the goal and admits it, whose proof construction finds a proof and whose
proof check replays it, the emitted theory carrying `by stored_proof`.
The fact carries the agent's marks, which the evaluation writes as
Isabelle attributes (§6)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal, NotRequired, TypedDict

from Isabelle_RPC_Host.unicode import IsaTerm

from ..model import Leaf, Theory, emit_lines
from ..plugin import TAT_node
from .common import Proof_Obligation, require_id_name, text_line
from .statement import (
    ATTRIBUTES_DEFS, STATEMENT_DEFS, Abbreviation, Any_Premise, Attributes, Attributes_RawAST, Statement,
    Statement_RawAST, Variable, abbrevs_text, check_statement, concept_fields, premise_text, statement_of,
    variables_text)

KINDS = ("lemma", "theorem", "corollary", "proposition")   # the Isar commands Isabelle treats alike


class Theorem_RawAST(TypedDict):
    kind: Literal["lemma", "theorem", "corollary", "proposition"]
    name: str
    statement: Statement_RawAST
    attributes: NotRequired[Attributes_RawAST]


@TAT_node
class Theorem(Proof_Obligation, Leaf):
    construct_schema = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "name": {"type": "string"},
            "statement": {"$ref": "#/$defs/Statement"},
            "attributes": {"$ref": "#/$defs/Attributes"},
        },
        "required": ["kind", "name", "statement"],
        "additionalProperties": False,
        "$defs": {**STATEMENT_DEFS, **ATTRIBUTES_DEFS},
    }
    argument_schema = Theorem_RawAST
    evaluation_callback = "TAT.Theorem.evaluate"
    valid_word, invalid_word = "valid statement", "invalid statement"       # the mark's first slot (§7)
    caption_joiner = " "                                                    # the marks after the id (§8)

    name: str
    statement: Statement
    attributes: Attributes
    concept_rule_attribute: IsaTerm | None      # recorded (§6): what `concept_rule` is written as, decided once
    cong_rule_attribute: IsaTerm | None         # recorded (§6): what `cong_rule` is written as, for the file

    def __init__(self, parent, state, name: str, statement: Statement, attributes: Attributes,
                 concept_rule_attribute: IsaTerm | None = None, cong_rule_attribute: IsaTerm | None = None):
        super().__init__(parent, state)
        self.name = name
        self.statement = statement
        self.attributes = attributes
        self.concept_rule_attribute = concept_rule_attribute
        self.cong_rule_attribute = cong_rule_attribute

    @classmethod
    async def gen(cls, config, raw: Theorem_RawAST):
        """§4: `name` against §1's grammar; the statement and the marks read."""
        require_id_name(raw["name"], "fact name")
        return cls(config.parent, config.state, raw["name"], statement_of(raw["statement"]),
                   Attributes.of_image(raw.get("attributes")))

    def check_fields(self):
        """§4's field check: the statement by the shared check."""
        check_statement(self.statement, "statement")

    def _fields_to_store(self, rows):
        rows.put("name", self.name)
        rows.put("statement", self.statement.image())
        rows.put("attributes", self.attributes.image())
        rows.put("concept_rule_attribute", _unicode(self.concept_rule_attribute))
        rows.put("cong_rule_attribute", _unicode(self.cong_rule_attribute))

    @classmethod
    def _fields_from_store(cls, config, rows):
        def recorded(field: str) -> IsaTerm | None:
            text = rows.get(field)
            return IsaTerm.from_agent(text) if text is not None else None
        return cls(config.parent, config.state, rows.get("name"), Statement.of_image(rows.get("statement")),
                   Attributes.of_image(rows.get("attributes")),
                   recorded("concept_rule_attribute"), recorded("cong_rule_attribute"))

    def goal_structure(self):
        return self.statement.structure()

    def message(self):
        """What `TAT.Theorem.evaluate` unpacks (§6): `kind`, `name` and the
        goal structure; then the marks and the two recorded attributes in
        `ascii`, None for none; then the premises' `concept` fields to check
        (`concept_fields`)."""
        return ((self.kind, self.name, *self.goal_structure()),
                (*self.attributes.wire(), _ascii(self.concept_rule_attribute), _ascii(self.cong_rule_attribute)),
                concept_fields(self.statement.premises, "statement.premises"))

    def record_from_evaluation(self, what):
        """§6: the two attributes `open_goal` yielded, recorded; the
        messages on what a concept provides and no structure reads, then the
        notice of a rule that others cover, which it yielded too, and the hint
        `after_admission` yielded, each where there is one."""
        (concept_rule, cong_rule, notice, structures), hint = what
        self.concept_rule_attribute = IsaTerm.from_isabelle(concept_rule) if concept_rule is not None else None
        self.cong_rule_attribute = IsaTerm.from_isabelle(cong_rule) if cong_rule is not None else None
        return tuple(IsaTerm.from_isabelle(m) for m in (*structures, notice, hint) if m is not None)

    def refutation_sentence(self, shown_id):
        """§7: what the failure block and the notification say when the
        agent refuted the statement."""
        return f"`{shown_id}` may not hold"

    # --- what it prints (§8)

    shows_every_field = True                # §8: at a quickview's focus too

    def print_fields(self, indent, out, mode, depth):
        """§8: the statement (`Statement.lines`), every premise after the
        name the lemma writes it with, and `english`, under `Recall` at
        depths 0 and 1 and at a quickview's focus."""
        emit_lines(indent, out, "\n".join([*self.statement.lines(self.statement.premise_names()),
                                           self.statement.english]))
        return False

    def caption(self, mode, depth):
        """§8: the marks, where the statement is printed — `print_fields`
        is about to run and the node is detailed."""
        return self.attributes.text() if self._shows_fields(mode, depth) else None

    # --- emission (§5)

    def emit(self, indent, out):
        emit_lines(indent, out, text_line(self.statement.english, (self.kind.capitalize(), [self.name])))
        print_name = self.enclosing(Theory).print_name   # every piece of Isabelle text through it (§5)
        s = self.statement
        attributes = [*(["simp"] if self.attributes.simp else []),
                      *(a.unicode for a in (self.concept_rule_attribute, self.cong_rule_attribute) if a is not None)]
        emit_lines(indent, out, long_form(self.kind, self.name, s.for_any, tuple(zip(s.premise_names(), s.premises)),
                                          s.conclusion, self.proof_text(out, None), print_name, attributes, s.abbrevs))
        return indent


def _unicode(text: IsaTerm | None) -> str | None:
    return text.unicode if text is not None else None


def _ascii(text: IsaTerm | None) -> str | None:
    return text.ascii if text is not None else None


def long_form(kind: str, name: str | IsaTerm, for_any: Sequence[Variable],
              premises: Sequence[tuple[IsaTerm | None, Any_Premise]], conclusion: IsaTerm, proof: str,
              write: Callable[[str | IsaTerm], str], attributes: Sequence[str] = (),
              abbrevs: Sequence[Abbreviation] = ()) -> str:
    """§5's command in its long form, every piece of Isabelle text through
    `write`: the kind and the name, the attributes in brackets when there
    are any, `fixes`, `abbrevs` and `assumes` when there are any — each
    premise with the name it is written with, as `Statement.premise_names`
    gives it, a name and a colon when it has one, a premise of the second
    form its proposition, then `(structure)` where it sets `use_syntax` —,
    `shows`, the terminal proof."""
    brackets = f" [{', '.join(attributes)}]" if attributes else ""
    lines = [f"{kind} {write(name)}{brackets}:"]
    if for_any:
        lines.append("  fixes " + variables_text(for_any, write))
    if abbrevs:
        lines.append("  abbrevs " + abbrevs_text(abbrevs, write))
    if premises:
        lines.append("  assumes " + " and ".join(premise_text(n, p, write, "(structure)") for n, p in premises))
    lines.append(f"  shows {write(conclusion)}")
    lines.append("  " + proof)
    return "\n".join(lines)
