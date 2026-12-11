# Copies every listing left in a buyer's cart (Commerce) into the same account's
# favorites (Marketplace). Idempotent: an existing favorite is kept, never duplicated.
# Cart rows are left in place; listings and their visibility are not touched.
param([string]$Project = 'kapo-local')
$ErrorActionPreference = 'Stop'

$pairs = docker exec "$Project-commerce-1" python -m django shell -c @'
import json
from kapo.models import CartItem
print(json.dumps([[str(i.cart_id), str(i.listing_id)] for i in CartItem.objects.all()]))
'@ | Select-Object -Last 1
if ($LASTEXITCODE -ne 0) { throw 'Could not read carts from Commerce.' }

$pairs | docker exec -i "$Project-marketplace-1" python -m django shell -c @'
import json, sys
from kapo.models import Favorite
pairs = json.loads(sys.stdin.read())
added = sum(Favorite.objects.get_or_create(user_id=u, listing_id=l)[1] for u, l in pairs)
print(f"cart items: {len(pairs)}, favorites added: {added}, already saved: {len(pairs) - added}")
'@
if ($LASTEXITCODE -ne 0) { throw 'Could not write favorites in Marketplace.' }
