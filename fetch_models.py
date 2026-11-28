import os
import sys

_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _AGENT_DIR not in sys.path:
    sys.path.insert(0, _AGENT_DIR)

import importlib
import api as _api_mod
_old_provider_models = getattr(_api_mod, "PROVIDER_MODELS", None)
importlib.reload(_api_mod)
from api import PROVIDER_MODELS, fetch_provider_models
if isinstance(_old_provider_models, dict) and _old_provider_models is not PROVIDER_MODELS:
    _old_provider_models.clear()
    _old_provider_models.update(PROVIDER_MODELS)

for _mod in list(sys.modules.values()):
    _pm = getattr(_mod, "PROVIDER_MODELS", None)
    if isinstance(_pm, dict) and _pm is not PROVIDER_MODELS:
        _pm.clear()
        _pm.update(PROVIDER_MODELS)

def main():
    print("=== Configured Default Fallback Chains (PROVIDER_MODELS) ===")
    for prov, defaults in PROVIDER_MODELS.items():
        print(f"  {prov}: {', '.join(defaults)}")

    print("\n=== Live Models from Provider APIs ===")
    for prov in PROVIDER_MODELS:
        try:
            models = fetch_provider_models(prov)
            print(f"\n[{prov.upper()}] ({len(models)} chat/text models available):")
            for m in models[:15]:
                print(f"  - {m}")
            if len(models) > 15:
                print(f"  ... and {len(models) - 15} more")
        except Exception as e:
            print(f"\n[{prov.upper()}] Error fetching live models: {e}")

if __name__ == "__main__":
    main()
