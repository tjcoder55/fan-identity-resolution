"""Source-specific cleaning quirks that don't generalize across sources.

Each submodule registers its function(s) into
scripts.common.cleaning_steps.STEP_REGISTRY on import -- importing this
package (as clean_pipeline.py does) is what makes those step names resolvable
from a SourceConfig.steps list.
"""

from . import comcast, fanatics, qualtrics, vivenu  # noqa: F401
