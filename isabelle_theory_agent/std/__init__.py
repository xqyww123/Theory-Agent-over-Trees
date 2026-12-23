"""The Python half of the plugin `Isabelle_Std` (MODULE_STRUCTURE §4.5):
what its classes share (`common`, node_classes/COMMON.md), then the node
classes of Isabelle's standard commands, one module per class, and the
plugin's tools, one module per tool, which importing this package
registers; and the plugin's instructions."""

from ..plugin import TAT_instructions
from . import (
    common as common, concept as concept, concept_context as concept_context, concept_instance as concept_instance,
    concept_rules as concept_rules, concept_syntax as concept_syntax,
    datatype as datatype, define as define, inductive as inductive,
    lift_definition as lift_definition, lifting_context as lifting_context, quotient_type as quotient_type,
    record as record, section as section, text as text, theorem as theorem, typedef as typedef,
    write_experience as write_experience)

# every agent's context, beside the term fields' description, which says it too (`common.TERM_DESCRIPTION`)
TAT_instructions("In every Isabelle/HOL term, annotate each literal number with its type, e.g. `n + (1::nat)`.")
TAT_instructions(concept.GUIDE)            # the concept guide (node_classes/CONCEPT.md §10)
TAT_instructions(write_experience.GUIDE, when=write_experience.offered)    # WRITE_EXPERIENCE.md §5
