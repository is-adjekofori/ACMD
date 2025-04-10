
from apps.inventory.models import *

def clean_table():
	# ReturnOrder.objects.all().delete()
	DACollectionRequest.objects.all().delete()
	StockCollectionRequest.objects.all().delete()
	NonStockableItemTransaction.objects.all().delete()
	RequestCart.objects.all().delete()
	for item in InventoryItem.objects.all():
		stocks = item.stocks.all()
		stocks.update(collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK)
		item.reserved_quantity = 0
		if item.item_type == InventoryItem.NON_STOCKABLE:
			item.quantity = 0
		else:
			item.quantity = stocks.count()
		item.save()