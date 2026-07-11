import requests

keys = {
    'OLD KEY': 'qKGxdwmD5B4Rbcz0rhEWE_I80uWT6ePZbDzSbn8NbLg_',
    'NEW KEY': 'm8CT4lik1nRMQi110hgwDFhNMU_xMkxRCfEgjThSSxsN'
}

for label, key in keys.items():
    print(f"\n=== {label} ===")
    token_resp = requests.post(
        'https://iam.cloud.ibm.com/identity/token',
        data={'grant_type': 'urn:ibm:params:oauth:grant-type:apikey', 'apikey': key},
        headers={'Content-Type': 'application/x-www-form-urlencoded'}
    )
    token = token_resp.json().get('access_token', '')
    if not token:
        print("Token FAILED:", token_resp.text[:100])
        continue

    print("Token OK")
    proj = requests.get(
        'https://api.dataplatform.cloud.ibm.com/v2/projects?limit=10',
        headers={'Authorization': f'Bearer {token}'}
    )
    projects = proj.json().get('resources', [])
    print(f"Projects found: {len(projects)}")
    for p in projects:
        name = p.get('entity', {}).get('name', '?')
        guid = p.get('metadata', {}).get('guid', '?')
        print(f"  - {name} | {guid}")

    # Check WML instances
    wml = requests.get(
        'https://resource-controller.cloud.ibm.com/v2/resource_instances?resource_id=pm-20',
        headers={'Authorization': f'Bearer {token}'}
    )
    instances = wml.json().get('resources', [])
    print(f"WML instances: {len(instances)}")
    for i in instances:
        print(f"  - {i.get('name')} | {i.get('region_id')} | {i.get('state')}")
