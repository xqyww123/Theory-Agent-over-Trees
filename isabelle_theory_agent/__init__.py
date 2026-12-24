"""TAT: a server that lets an agent write Isabelle theories by editing a
forest of trees.

Importing the package registers its remote procedures, which is what
`Remote_Procedure_Calling.load ["isabelle_theory_agent"]` on the ML side
relies on.
"""

from . import toplevel as toplevel
