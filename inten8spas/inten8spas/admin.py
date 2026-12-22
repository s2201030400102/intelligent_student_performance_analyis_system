from django.contrib import admin

# Register your models here.
from django.shortcuts import render


def home_page(request):
    return render(request, 'welcome.html')

