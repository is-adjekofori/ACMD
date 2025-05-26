
from apps.inventory.models import *

def clean_table():
	# ReturnOrder.objects.all().delete()
	DACollectionRequest.objects.all().delete()
	StockCollectionRequest.objects.all().delete()
	FluidInventoryStock.objects.all().delete()
	RequestCart.objects.all().delete()
	for item in InventoryItem.objects.all():
		stocks = item.stocks.all()
		stocks.update(collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK)
		item.reserved_quantity = 0
		if item.volume_type in (VolumeTypeChoices.Consumables, VolumeTypeChoices.Expendables):
			item.quantity = 0
		else:
			item.quantity = stocks.count()
		item.save()
		
		
def dummy_request(items=None):
	user = CustomUser.objects.all().first()
	info = ActionInfo.objects.create(by=user)
	cart = RequestCart.objects.create()
	request = StockCollectionRequest.objects.create(create_info=info)
	if not items:
		items = (
			{
				'name': 'Petrol',
				'amt': 1000,
			},
			{
				'name': 'Propellar',
				'amt': 3,
			}
		)
	
	inventory_items = InventoryItem.objects.filter(name__in=[item['name'] for item in items])
	da_requests = []
	for i, item in enumerate(inventory_items):
		da_request = DACollectionRequest.objects.create(item=item, requested_quantity=items[i]['amt'], collection_request=request)
		da_requests.append(da_request)
		
		
	request.forward_request(user, da_requests, cart)
	# request.approve_request(user, da_requests)
	# request.issue_request()
	# request.status =  StateChoices.ISSUED
	# request.save()
	