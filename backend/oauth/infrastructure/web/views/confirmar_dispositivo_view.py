# oauth/infrastructure/web/views/confirmar_dispositivo_view.py — dar (o no) acceso al dispositivo (ejercicio 3 del módulo 90)
from oauth2_provider.views import device as dot

from oauth.infrastructure.web.aviso_de_acceso import avisar_del_acceso


class ConfirmarDispositivoView(dot.DeviceConfirmView):
    template_name = "oauth/dispositivo_confirmar.html"

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        if form.cleaned_data["action"] == "accept":  # módulo 92: como en el consentimiento, un aviso por email
            avisar_del_acceso(self.request.user.pk, self.kwargs["client_id"])
        return respuesta
