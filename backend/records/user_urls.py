"""Item actions that aren't tied to one project, such as moving an email between your projects."""
from django.urls import path

from records.move_api import MoveItemView

urlpatterns = [path("<uuid:item_id>/move/", MoveItemView.as_view())]
