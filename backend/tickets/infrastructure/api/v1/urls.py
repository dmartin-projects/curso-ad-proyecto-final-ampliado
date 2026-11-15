# tickets/infrastructure/api/v1/urls.py — las rutas de los tickets: la app es dueña de sus endpoints (módulos 74 y 88)
from django.urls import path
from rest_framework.routers import DefaultRouter

from tickets.infrastructure.api.v1.views.lectura_remota_views import EntregarLecturaView, ReclamarParaLeerView
from tickets.infrastructure.api.v1.views.ticket_viewset import TicketViewSet

router = DefaultRouter()
router.register(r"hogares/(?P<hogar_pk>\d+)/tickets", TicketViewSet, basename="ticket")

# Módulo 86b: solo para la Lambda que lee los tickets (peticiones firmadas)
urlpatterns = [
    *router.urls,
    path("interno/tickets/<int:ticket_id>/reclamar/", ReclamarParaLeerView.as_view(), name="ticket-reclamar"),
    path("interno/tickets/<int:ticket_id>/entregar/", EntregarLecturaView.as_view(), name="ticket-entregar"),
]
