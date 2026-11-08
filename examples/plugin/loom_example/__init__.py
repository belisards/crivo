"""Offline extension example, not a real literature search or production login."""
from copy import deepcopy
from reviewloom.plugins import SCOPING

def register(registry):
    method = deepcopy(SCOPING)
    method.update(id='example-mapping', name='Example evidence mapping', decisions=['map', 'uncertain'], version='1.0.0')
    registry.methods[method['id']] = method
    registry.search['example-fixture'] = lambda query, config: [{
        'title': 'Synthetic search extension result',
        'abstract': 'Offline plugin demonstration, not research evidence.',
        'query_name': query['name'],
    }]
    # Deny-all illustrates the auth hook without distributing an insecure password.
    registry.auth['example-deny-all'] = lambda headers: False
