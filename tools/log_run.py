"""Record a run that crashed (called by the workflows when a step fails):
    python tools/log_run.py short failed "reason"  """
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import runlog  # noqa: E402

job, outcome = sys.argv[1], sys.argv[2]
runlog.log(job, outcome, reason=sys.argv[3] if len(sys.argv) > 3 else "")
