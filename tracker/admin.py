from django.contrib import admin
from .models import Goal, Transaction

admin.site.register(Goal)
admin.site.register(Transaction)