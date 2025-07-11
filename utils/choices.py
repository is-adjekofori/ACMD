from django.db import models
from django.utils.translation import gettext_lazy as _


class RoleChoices(models.TextChoices):
	COMMANDER = 'COM', _('Commander')
	CO = 'CO', _('CO 27MSW')
	INVENTORY_MANAGER = 'IM', _('Inventory Personnel')
	ECO = 'ECO', _('ECO')
	ECO_PERSONNEL = 'EP', _('ECO Personnel')
	# TODO: Add an additional role for department users
	AV = 'AV', _('Avionics 43EW')
	AF = 'AF', _('Airframe 40EW')
	EG = 'EG', _('Engine 47EW')
	DTO = 'DTO', _('Depo Transport Officer')
	TOOL_ADMIN = 'TA', _('Tool Inventory Admin')
	TOOL_PERSONNEL = 'TP', _('Tool Inventory Personnel')
	
	
class RankChoices(models.TextChoices):
	AIR_VICE_MARSHAL = 'AVM', _('Air Vice Marshal')
	AIR_COMMODORE = 'AC', _('Air Commodore')
	GROUP_CAPTAIN = 'GC', _('Group Captain')
	WING_COMMANDER = 'WC', _('Wing Commander')
	SQUADRON_LEADER = 'SL', _('Squadron Leader')
	FLIGHT_LIEUTENANT = 'FL', _('Flight Lieutenant')
	FLYING_OFFICER = 'FO', _('Flying Officer')
	PILOT_OFFICER = 'PO', _('Pilot Officer')
	AIR_WARRANT_OFFICER = 'AWO', _('Air Warrant Officer')
	MASTER_WARRANT_OFFICER = 'MWO', _('Master Warrant Officer')
	WARRANT_OFFICER = 'WO', _('Warrant Officer')
	FLIGHT_SERGEANT = 'FS', _('Flight Sergeant')
	SERGEANT = 'SGT', _('Sergeant')
	CORPORAL = 'CPL', _('Corporal')
	LANCE_CORPORAL = 'LCPL', _('Lance Corporal')
	ACM_ACW = 'ACM', _('ACM/ACW')
	CIVILIAN = 'CIV', _('Civilian')
	
	
class StateChoices(models.TextChoices):
	# TODO: Switch approve to issued
	CANCEL = "CAN", "Canceled"
	ACCEPTED = "ACCP", "Accepted"
	PENDING = 'PEND', 'Pending'
	REJECTED = 'REJ', 'Rejected'
	APPROVED = 'APPR',  'Approved'
	ISSUED = "ISD", "Fulfilled"
	COLLECTED = "COLL", "Collected"
	RETURNED = 'RET',  'Returned'
	INIT_RETRUN = 'INRET',  'Return Initialized'
	FORWARDED = 'FOR', 'Forwarded'
	APPR_RET = 'APR', 'Approved Return Request'

class UnitChoices(models.TextChoices):
	PCS = "pcs", "PCS"
	LITER = "ltr", "LTR"
	EACH = "each", "EA"
	CAN = "can", "CAN"
	PACKS = "pcks", "PCKS"
	KILOGRAM = "kg", "KG"
	GRAMS = "grams", "Grams"
	

class VolumeTypeChoices(models.TextChoices):
	Rotables = "stockable", "Rotables"
	Expendables = "non-stockable", "Expendables"
	Consumables = "cons", "Consumables"
	

class SystemUser(models.TextChoices):
	PartsInventory = "inv", "Parts Inventory"
	ToolsInventory = "tls", "Tools Inventory"
	
