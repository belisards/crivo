"""Optional method extension example. The core bundles only the OpenAlex connector."""

from copy import deepcopy

from crivo.plugins import SCOPING


def register(registry):
    method = deepcopy(SCOPING)
    method.update(id='example-mapping', name='Example evidence mapping', decisions=['map', 'uncertain'], version='1.0.0')
    registry.methods[method['id']] = method
