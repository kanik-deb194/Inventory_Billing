from django import forms

from .models import ReorderRequest


class ReorderStatusForm(forms.Form):
    status = forms.ChoiceField(
        choices=[
            (ReorderRequest.Status.SENT, "Notify supplier again"),
            (ReorderRequest.Status.RECEIVED, "Received"),
            (ReorderRequest.Status.CANCELLED, "Cancelled"),
        ]
    )
