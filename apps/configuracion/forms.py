
from django import forms
from .models import ConfiguracionSistema


class ConfiguracionSistemaForm(forms.ModelForm):

    tipografia = forms.ChoiceField(
        choices=[
            ("Inter", "Inter"),
            ("Arial", "Arial"),
            ("Roboto", "Roboto"),
            ("Poppins", "Poppins"),
            ("Open Sans", "Open Sans"),
            ("Montserrat", "Montserrat"),
        ],
        initial="Inter",
        required=True,
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
        label="Tipografía",
    )

    class Meta:
        model = ConfiguracionSistema

        fields = [
            "nombre_comercial",
            "nombre_sistema",
            "logo",
            "favicon",
            "propietario",
            "nit",
            "direccion",
            "telefono",
            "color_principal",
            "color_secundario",
            "color_fondo",
            "color_tarjeta",
            "color_texto",
            "tipografia",
            "tema",
        ]

        widgets = {
            "nombre_comercial": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nombre comercial del negocio",
            }),

            "nombre_sistema": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nombre del sistema",
            }),

            "logo": forms.ClearableFileInput(attrs={
                "class": "form-control",
            }),

            "favicon": forms.ClearableFileInput(attrs={
                "class": "form-control",
            }),

            "propietario": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nombre del propietario",
            }),

            "nit": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Número de NIT",
            }),

            "direccion": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Dirección del negocio",
            }),

            "telefono": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Número de teléfono",
            }),

            "color_principal": forms.TextInput(attrs={
                "type": "color",
                "class": "form-control form-control-color",
            }),

            "color_secundario": forms.TextInput(attrs={
                "type": "color",
                "class": "form-control form-control-color",
            }),

            "color_fondo": forms.TextInput(attrs={
                "type": "color",
                "class": "form-control form-control-color",
            }),

            "color_tarjeta": forms.TextInput(attrs={
                "type": "color",
                "class": "form-control form-control-color",
            }),

            "color_texto": forms.TextInput(attrs={
                "type": "color",
                "class": "form-control form-control-color",
            }),

            "tema": forms.Select(attrs={
                "class": "form-control",
            }),
        }

        labels = {
            "nombre_comercial": "Nombre comercial",
            "nombre_sistema": "Nombre del sistema",
            "logo": "Logotipo",
            "favicon": "Favicon",
            "propietario": "Propietario",
            "nit": "NIT",
            "direccion": "Dirección",
            "telefono": "Teléfono",
            "color_principal": "Color principal",
            "color_secundario": "Color secundario",
            "color_fondo": "Color de fondo general",
            "color_tarjeta": "Color de las tarjetas",
            "color_texto": "Color del texto",
            "tema": "Tema visual",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if not self.is_bound and not self.instance.tipografia:
            self.fields["tipografia"].initial = "Inter"
