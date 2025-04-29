
from django.db import models
from django.utils import timezone
from utils.choices import StateChoices, UnitChoices, VolumeTypeChoices
from django.contrib.auth import get_user_model
from apps.inventory.models import InventoryItem, InventoryStock, FluidInventoryStock, StockCollectionRequest, \
	ActionInfo


CustomUser = get_user_model()

# Create your models here.

class ReturnOrder(models.Model):
	class ReturnStatusChoice(models.TextChoices):
		PENDING = StateChoices.PENDING
		APPROVED = StateChoices.APPROVED
		RETURNED = StateChoices.RETURNED
		REJECTED = StateChoices.REJECTED

	status = models.CharField(max_length=10, choices=ReturnStatusChoice, default=ReturnStatusChoice.PENDING)
	collect_info = models.ForeignKey(ActionInfo, on_delete=models.PROTECT, related_name='+', null=True, blank=True)
	approved_by = models.ForeignKey(CustomUser, on_delete=models.PROTECT, related_name='return_approved', null=True,
	                                blank=True)
	approved_at = models.DateTimeField(null=True, blank=True)
	reject_info = models.ForeignKey(ActionInfo, on_delete=models.PROTECT, related_name='+', null=True, blank=True)
	
	# For ECO
	create_info = models.ForeignKey(ActionInfo, on_delete=models.PROTECT, related_name='+', null=True, blank=True)
	stamp_info =models.ForeignKey(ActionInfo, on_delete=models.PROTECT, related_name='+', null=True, blank=True)
	remarks = models.TextField(null=True, blank=True)

	def __str__(self):
		return f'RET-{self.pk:05X}'
		
	
class NewStockReturnOrder(ReturnOrder):
	name = models.CharField(max_length=200, unique=True)
	volume_type = models.CharField(max_length=20, choices=VolumeTypeChoices, default=VolumeTypeChoices.STOCKABLE)
	unit_of_measurement = models.CharField(max_length=20, choices=UnitChoices, default=UnitChoices.PCS)
	quantity = models.PositiveIntegerField(default=0)
	returned_qty = models.PositiveIntegerField(null=True, blank=True)
	con_code = models.CharField(max_length=3, choices=[("S", "Serviceable"), ("U/S", "Unserviceable")])
	items = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, null=True, blank=True)
	type_ = 'new_inventory'
	def __getattribute__(self, item):
		"""This override is an ad hoc hack to provide a similar api to CollectedStockReturnOrder"""
		if item == "return_items":
			return [
					{
						"item": self.items or {
							'name': self.name,
							"part_number": "",
							"unit_of_measurement": self.unit_of_measurement,
							'volume_type': self.volume_type
						},
						'con_code': self.con_code,
						'mod_amt': self.quantity,
						'consumable': None,
						'stocks': self.items.stocks.all() if self.items else [],
						'returned_qty': self.returned_qty
					}
				]
		return super().__getattribute__(item)
	
	def reject_return(self, user):
		self.status = StateChoices.REJECTED
		self.reject_info = ActionInfo.objects.create(by=user)
		self.save(update_fields=['status', 'reject_info'])
		
	def approve_return(self, user):
		self.status = StateChoices.APPROVED
		self.approved_by = user
		self.approved_at = timezone.now()
		self.save(update_fields=['status', 'approved_by', 'approved_at'])
		
	def collect_return(self, user, item, qty):
		self.items = item
		self.collect_info = ActionInfo.objects.create(by=user)
		self.status = StateChoices.RETURNED
		self.returned_qty = qty
		self.save(update_fields=['collect_info', 'items', 'status', 'returned_qty'])
		


class CollectedStockReturnOrder(ReturnOrder):
	collection_request = models.ForeignKey(StockCollectionRequest, on_delete=models.CASCADE, related_name='return_order')
	items = models.ManyToManyField(InventoryItem, related_name='return_instance', through='ReturnOrderInventoryItems')
	type_ = "collected_inventory"
	@property
	def return_items(self):
		return ReturnOrderInventoryItems.objects.filter(return_order=self)
	
	def add_stock(self, item, stocks, serviceable):
		through_model = self.items.through
		item = through_model.objects.create(return_order=self, item=item, mod_amt=stocks.count(), con_code="S" if serviceable else "U/S")
		item.stocks.add(*stocks)
		return stocks.update(collection_status=StateChoices.INIT_RETRUN)
	
	def add_consumable(self, item, consumable, qty, serviceable):
		assert consumable.quantity_changed >= qty, 'Can only return quantity collected'
		through_model = self.items.through
		through_model.objects.create(return_order=self, item=item, mod_amt=qty, consumable=consumable, con_code="S" if serviceable else "U/S")
	
	def approve_return(self, user):
		self.status = StateChoices.APPROVED
		self.approved_by = user
		self.approved_at = timezone.now()
		self.save(update_fields=['status', 'approved_by', 'approved_at'])
	
	def reject_return(self, user, ids=None):
		# self.status = StateChoices.REJECTED
		# self.reject_info = ActionInfo.objects.create(by=user)
		if ids:
			ids = {i['item_id']: i['stock_ids'] for i in ids}
			return_inv = ReturnOrderInventoryItems.objects.filter(return_order=self, id__in=ids.keys())
			for item in return_inv:
				if item.item.volume_type == VolumeTypeChoices.STOCKABLE:
					item.stocks.filter(id__in=ids[item.pk]).update(collection_status=StateChoices.COLLECTED)
					item.stocks.remove(*ids[item.pk])
					print(ids[item.pk])
				
				else:
					item.consumable = None
					item.save(update_fields=['consumable'])
		else:
			pass
		# self.save(update_fields=['status', 'reject_info'])
	
	def collect_return(self, user):
		self.status = StateChoices.RETURNED
		self.collect_info = ActionInfo.objects.create(by=user)
		inventory_items = ReturnOrderInventoryItems.objects.select_related('item').filter(return_order=self)
		for item in inventory_items:
			if item.item.volume_type == VolumeTypeChoices.STOCKABLE:
				item.return_stocks()
			else:
				item.mod_consumable()
		self.save(update_fields=['status', 'collect_info'])


class ReturnOrderInventoryItems(models.Model):
	item =  models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name='+')
	return_order = models.ForeignKey(CollectedStockReturnOrder, on_delete=models.CASCADE, related_name='consumables')
	consumable = models.ForeignKey(FluidInventoryStock, on_delete=models.CASCADE, related_name='+', null=True, blank=True)
	stocks = models.ManyToManyField(InventoryStock,  related_name='+')
	mod_amt = models.PositiveIntegerField()
	con_code = models.CharField(max_length=3, choices=[("S", "Serviceable"), ("U/S", "Unserviceable")])
	returned_qty = models.PositiveIntegerField(null=True, blank=True)

	def mod_consumable(self):
		self.consumable.quantity_changed -= self.mod_amt
		self.consumable.status = FluidInventoryStock.StatusChoice.MODIFIED
		self.consumable.inventory_item.update_quantity(self.mod_amt)
		self.consumable.save(update_fields=['quantity_changed', 'status'])
		self.returned_qty = self.mod_amt
		self.save(update_fields=['returned_qty'])
		
	def return_stocks(self):
		self.returned_qty = self.stocks.filter(collection_status=StateChoices.INIT_RETRUN).update(
			collection_status=InventoryStock.InventoryStockCollectionChoices.IN_STOCK
		)
		self.item.update_quantity(self.returned_qty)
		self.save(update_fields=['returned_qty'])
		


	
	
		

