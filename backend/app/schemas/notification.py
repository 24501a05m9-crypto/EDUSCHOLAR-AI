from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class NotificationCategory(str, Enum):
    NEW_MATCHING_SCHOLARSHIP = "NEW_MATCHING_SCHOLARSHIP"
    SCHOLARSHIP_DEADLINE = "SCHOLARSHIP_DEADLINE"
    APPLICATION_STATUS = "APPLICATION_STATUS"
    NEW_SCHOLARSHIP_ANNOUNCEMENT = "NEW_SCHOLARSHIP_ANNOUNCEMENT"
    ACCOUNT_UPDATE = "ACCOUNT_UPDATE"


class EmailDeliveryStatus(str, Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    RETRYING = "RETRYING"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class NotificationResponse(BaseModel):
    id: str
    user_id: str
    category: NotificationCategory
    title: str
    message: str
    link: Optional[str] = None
    scholarship_id: Optional[str] = None
    application_id: Optional[str] = None
    is_read: bool = False
    read_at: Optional[datetime] = None
    created_at: datetime
    email_status: Optional[EmailDeliveryStatus] = None

    model_config = ConfigDict(from_attributes=True)


class PaginatedNotificationResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
    total_pages: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class CategoryEmailPreferences(BaseModel):
    NEW_MATCHING_SCHOLARSHIP: bool = True
    SCHOLARSHIP_DEADLINE: bool = True
    APPLICATION_STATUS: bool = True
    NEW_SCHOLARSHIP_ANNOUNCEMENT: bool = True
    ACCOUNT_UPDATE: bool = True


class NotificationPreferencesResponse(BaseModel):
    user_id: str
    email_enabled: bool = True
    in_app_enabled: bool = True
    categories: CategoryEmailPreferences = Field(
        default_factory=CategoryEmailPreferences
    )
    updated_at: Optional[datetime] = None


class NotificationPreferencesUpdate(BaseModel):
    email_enabled: Optional[bool] = None
    in_app_enabled: Optional[bool] = None
    categories: Optional[CategoryEmailPreferences] = None


class MarkAllReadResponse(BaseModel):
    updated_count: int


class EmailDeliveryResponse(BaseModel):
    id: str
    notification_id: str
    user_id: str
    recipient_email: str
    category: NotificationCategory
    subject: str
    status: EmailDeliveryStatus
    attempts: int
    max_attempts: int
    last_error: Optional[str] = None
    next_retry_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
