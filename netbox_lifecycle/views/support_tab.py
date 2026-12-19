from django.contrib.contenttypes.models import ContentType
from django.utils.translation import gettext_lazy as _
from netbox.views import generic
from netbox.ui import layout, panels
from utilities.views import ViewTab, register_model_view

from dcim.models import Device, Module
from netbox_lifecycle.models import (
    LicenseAssignment,
    SupportContractAssignment,
    hardware,
)
from netbox_lifecycle.template_content import (
    PLUGIN_SETTINGS,
    get_contract_panel,
    get_license_panel,
)
from netbox_lifecycle.ui import (
    HardwareLifecycleDatesPanel,
    HardwareLifecyclePanel,
)
from virtualization.models import VirtualMachine

__all__ = (
    'DeviceSupportTabView',
    'ModuleSupportTabView',
    'VirtualMachineSupportTabView',
)

# The Support tab is populated with whichever features the operator has
# pointed at it via the *_card_position settings accepting 'tab' (along
# side the classic left_page/right_page/full_width_page card positions).
# Filter field on SupportContractAssignment / LicenseAssignment per host
# model, matching the template extensions' field_name convention.
FIELD_NAMES = {
    'device': 'device_id',
    'module': 'module_id',
    'virtualmachine': 'virtual_machine_id',
}

LIFECYCLE_SOURCE = {
    # Hardware lifecycle records attach to the *type* on device/module pages
    'device': ('devicetype', 'device_type_id'),
    'module': ('moduletype', 'module_type_id'),
}


def _model_name(instance):
    return instance._meta.model_name


def _tab_features(model_name):
    """The features the operator has configured onto the Support tab."""
    features = []
    if PLUGIN_SETTINGS.get('contract_card_position') == 'tab':
        features.append('contract')
    if PLUGIN_SETTINGS.get('license_card_position') == 'tab':
        features.append('license')
    if (
        PLUGIN_SETTINGS.get('lifecycle_card_position') == 'tab'
        and model_name in LIFECYCLE_SOURCE
    ):
        features.append('lifecycle')
    return features


def _lifecycle_for(instance, lifecycle_app_label, object_id_attr):
    """The hardware lifecycle record attached to the instance's type, if any."""
    content_type = ContentType.objects.get(app_label='dcim', model=lifecycle_app_label)
    return hardware.HardwareLifecycle.objects.filter(
        assigned_object_id=getattr(instance, object_id_attr, instance.id),
        assigned_object_type_id=content_type.id,
    ).first()


def _assignment_badge(instance):
    fk = FIELD_NAMES[_model_name(instance)].removesuffix('_id')
    return SupportContractAssignment.objects.filter(**{fk: instance}).count()


def _has_support_content(instance):
    """
    Tab visibility: at least one feature configured for the tab has data
    to show. Contract/license presence is per-object; the hardware
    lifecycle lives on the object's type.
    """
    name = _model_name(instance)
    features = _tab_features(name)
    fk = FIELD_NAMES[name].removesuffix('_id')
    if 'contract' in features and SupportContractAssignment.objects.filter(**{fk: instance}).exists():
        return True
    if 'license' in features and LicenseAssignment.objects.filter(**{fk: instance}).exists():
        return True
    if 'lifecycle' in features:
        app_label, object_id_attr = LIFECYCLE_SOURCE[name]
        return _lifecycle_for(instance, app_label, object_id_attr) is not None
    return False


class LifecycleInfoPanel(panels.Panel):
    """
    Both hardware-lifecycle attribute panels rendered against the
    lifecycle record of the object's type (mirrors LifecycleMixin's
    card rendering for placement inside a layout).
    """

    def __init__(self, lifecycle_app_label, object_id_attr):
        self.lifecycle_app_label = lifecycle_app_label
        self.object_id_attr = object_id_attr
        super().__init__()

    def render(self, context):
        instance = context.get('object')
        lifecycle = _lifecycle_for(instance, self.lifecycle_app_label, self.object_id_attr)
        # Inside a layout the template engine hands us a RequestContext,
        # which is not a plain mapping - flatten it before re-keying.
        flat = context.flatten() if hasattr(context, 'flatten') else dict(context)
        flat['object'] = lifecycle
        return (
            HardwareLifecyclePanel().render(flat)
            + HardwareLifecycleDatesPanel().render(flat)
        )


def _support_layout(model_name):
    left = []
    right = []
    features = _tab_features(model_name)
    if 'contract' in features:
        left.append(get_contract_panel(model_name, FIELD_NAMES[model_name]))
    if 'license' in features:
        right.append(get_license_panel(model_name, FIELD_NAMES[model_name]))
    if 'lifecycle' in features:
        right.append(LifecycleInfoPanel(*LIFECYCLE_SOURCE[model_name]))
    return layout.SimpleLayout(left_panels=left, right_panels=right)


class BaseSupportTabView(generic.ObjectView):
    template_name = 'generic/object.html'
    actions = ()


@register_model_view(Device, 'support')
class DeviceSupportTabView(BaseSupportTabView):
    queryset = Device.objects.all()
    layout = _support_layout('device')
    tab = ViewTab(
        label=_('Support'),
        visible=_has_support_content,
        badge=_assignment_badge,
        permission='netbox_lifecycle.view_supportcontractassignment',
    )


@register_model_view(Module, 'support')
class ModuleSupportTabView(BaseSupportTabView):
    queryset = Module.objects.all()
    layout = _support_layout('module')
    tab = ViewTab(
        label=_('Support'),
        visible=_has_support_content,
        badge=_assignment_badge,
        permission='netbox_lifecycle.view_supportcontractassignment',
    )


@register_model_view(VirtualMachine, 'support')
class VirtualMachineSupportTabView(BaseSupportTabView):
    queryset = VirtualMachine.objects.all()
    layout = _support_layout('virtualmachine')
    tab = ViewTab(
        label=_('Support'),
        visible=_has_support_content,
        badge=_assignment_badge,
        permission='netbox_lifecycle.view_supportcontractassignment',
    )
