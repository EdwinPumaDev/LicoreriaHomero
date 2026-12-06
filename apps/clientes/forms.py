
from django import forms
from apps.clientes.models import Cliente


class ClienteForm(forms.ModelForm):

    class Meta:
        model = Cliente

        fields = [
            "nombre",
            "telefono",
            "ci_nit",
            "direccion",
            "activo",
        ]

        widgets = {
            "nombre": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nombre completo del cliente",
            }),

            "telefono": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Ej. 70000000",
            }),

            "ci_nit": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Carnet o NIT (opcional)",
            }),

            "direccion": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Dirección del cliente",
            }),

            "activo": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

        labels = {
            "nombre": "Nombre completo",
            "telefono": "Teléfono",
            "ci_nit": "CI / NIT",
            "direccion": "Dirección",
            "activo": "Cliente activo",
        }

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()

        if len(nombre) < 3:
            raise forms.ValidationError(
                "El nombre debe tener al menos 3 caracteres."
            )

        return nombre

    def clean_telefono(self):
        telefono = self.cleaned_data.get("telefono", "").strip()

        if telefono and not telefono.replace("+", "").isdigit():
            raise forms.ValidationError(
                "Introduce un número de teléfono válido."
            )

        return telefono

    def clean_ci_nit(self):
        ci_nit = self.cleaned_data.get("ci_nit", "").strip()

        if not ci_nit:
            return None

        consulta = Cliente.objects.filter(ci_nit__iexact=ci_nit)

        if self.instance.pk:
            consulta = consulta.exclude(pk=self.instance.pk)

        if consulta.exists():
            raise forms.ValidationError(
                "Este CI / NIT ya está registrado."
            )

        return ci_nit
