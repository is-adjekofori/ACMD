import logging
from celery import shared_task
from datetime import datetime, timedelta
from .models import InventoryStock

logger = logging.getLogger(__name__)

@shared_task
def update_expired_stocks():
    # Example logic to update expired stocks
    logger.info("Starting task: update_expired_stocks")
    
    today = datetime.now().date()
    expired_stocks = InventoryStock.objects.filter(expiry_date__lte=today, collected=False, status='G')
    count = expired_stocks.count()
    logger.info(f"Found {count} expired stocks.")
    
    for stock in expired_stocks:
        stock.status = 'B'
        stock.save()
        
        
        logger.info(f"Stock {stock.id} marked as expired.")

    logger.info("Task completed.")
    
    return f'{expired_stocks.count()} stocks marked as expired.'
