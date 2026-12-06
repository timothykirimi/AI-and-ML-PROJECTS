from django.urls import path
from . import views

app_name = 'chatbot'

urlpatterns = [
    path('', views.chat_home, name='home'),
    path('new/', views.new_session, name='new_session'),
    path('session/<int:session_id>/', views.chat_session, name='session'),
    path('send/', views.send_message, name='send_message'),
    path('session/<int:session_id>/end/', views.end_session, name='end_session'),
    path('session/<int:session_id>/delete/', views.delete_session, name='delete_session'),
]
