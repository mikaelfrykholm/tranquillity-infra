#!/usr/bin/env python3
import os
import sys
import structlog
import time
from dotenv import load_dotenv
import pynetbox

logger = structlog.getLogger()


def leases4_committed(nb) -> int:
    """Kea has commited this lease; Sync ip and mac to netbox"""

    client_ip = os.environ.get("QUERY4_CIADDR")
    
    # We save txid in description so we can match different invocations of this script to the same dhcp transaction.
    txid = os.environ.get("QUERY4_TXID") 
    dns_name = None
    try:
        with open(f"/usr/share/kea/scripts/transactions/{txid}","r") as transaction_file:
            dns_name = transaction_file.read()
    except FileNotFoundError as e:
        time.sleep(1)
        with open(f"/usr/share/kea/scripts/transactions/{txid}","r") as transaction_file:
            dns_name = transaction_file.read()

    try:
        nb_ip = nb.ipam.ip_addresses.get(address=f"{client_ip}/24")
    except ValueError as e:
        logger.error(f"Got multiple ips when searching for {client_ip}/24")
        logger.exception(e, client_ip=client_ip, stack_info=True)
        os.remove(f"/usr/share/kea/scripts/transactions/{txid}")
        return(-1)

    if not nb_ip:
        nb_ip = nb.ipam.ip_addresses.create(address=f"{client_ip}/24")
    nb_ip.status = "active"
    nb_ip.dns_name = dns_name
    client_mac = os.environ.get("QUERY4_HWADDR")
    nb_mac = nb.dcim.mac_addresses.get(mac_address=client_mac)
    if not nb_mac:
        nb_mac = nb.dcim.mac_addresses.create(mac_address=client_mac)
    nb_mac.description = f"Assigned to {nb_ip.address} by dhcp"
    nb_ip.description = f"Assigned to {nb_mac.mac_address} by dhcp"
    nb_mac.save()
    nb_ip.save()
    os.remove(f"/usr/share/kea/scripts/transactions/{txid}")

    return 0

def lease4_renew() -> int:
    """Kea has recieved a request for this lease."""
    txid = os.environ.get("QUERY4_TXID") 
    with open(f"/usr/share/kea/scripts/transactions/{txid}", 'w') as transaction_file:
        transaction_file.write(os.environ.get("LEASE4_HOSTNAME"))


if __name__ == "__main__":
    logger.debug(" ".join(sys.argv))
    logger.debug(os.environ)  
    load_dotenv()
    api_token = os.environ.get("NETBOX_API_KEY")
    nb_url = os.environ.get("NETBOX_API")
    if not api_token or not nb_url:
        logger.error("Missing NETBOX_API_KEY or NETBOX_API env variables.")
        sys.exit(0)  # We fail silently to not disturb kea
    nb = pynetbox.api(f"{nb_url}", token=api_token)
    if sys.argv[1] == "lease4_renew":
        lease4_renew()
    if sys.argv[1] == "leases4_committed":
        sys.exit(leases4_committed(nb))
