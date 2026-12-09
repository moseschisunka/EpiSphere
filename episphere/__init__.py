"""EpiSphere: which of this week's counts need a call?

Copyright (C) 2026 Africa Public Health Task Force.
Free software under the GNU Affero General Public License, version 3. See LICENSE and NOTICE.
"""
from .detect import Assessment, Settings, assess, scan

__all__ = ["Assessment", "Settings", "assess", "scan"]
__version__ = "2.0.0a1"
__owner__ = "Africa Public Health Task Force"
