from sentinel.auth import create_user


def login_as(client, username, password):
    client.get('/login')
    with client.session_transaction() as s:
        csrf = s['csrf']
    return client.post('/login', data={'username': username, 'password': password, 'csrf': csrf})


def login_test_admin(app, client):
    with app.app_context():
        create_user('test-admin', 'test-password-123', 'admin')
    assert login_as(client, 'test-admin', 'test-password-123').status_code == 302
