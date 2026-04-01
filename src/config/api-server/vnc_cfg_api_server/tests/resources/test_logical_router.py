#
# Copyright (c) 2013,2014 Juniper Networks, Inc. All rights reserved.
#


import logging
import uuid

from cfgm_common import get_lr_internal_vn_name
from netaddr import IPNetwork
from testtools import ExpectedException
from vnc_api.exceptions import BadRequest
from vnc_api.exceptions import NoIdError
from vnc_api.exceptions import RefsExistError
from vnc_api.gen.resource_client import Domain
from vnc_api.gen.resource_client import InstanceIp
from vnc_api.gen.resource_client import LogicalRouter
from vnc_api.gen.resource_client import NetworkIpam
from vnc_api.gen.resource_client import Project
from vnc_api.gen.resource_client import RouteTable
from vnc_api.gen.resource_client import VirtualMachine
from vnc_api.gen.resource_client import VirtualMachineInterface
from vnc_api.gen.resource_client import VirtualNetwork
from vnc_api.gen.resource_xsd import IdPermsType
from vnc_api.gen.resource_xsd import IpamSubnetType
from vnc_api.gen.resource_xsd import IpamType
from vnc_api.gen.resource_xsd import RouteTableType
from vnc_api.gen.resource_xsd import RouteType
from vnc_api.gen.resource_xsd import SubnetType
from vnc_api.gen.resource_xsd import VirtualNetworkType
from vnc_api.gen.resource_xsd import VnSubnetsType

from vnc_cfg_api_server.tests import test_case


logger = logging.getLogger(__name__)


class TestLogicalRouter(test_case.ApiServerTestCase):
    @classmethod
    def setUpClass(cls, *args, **kwargs):
        cls.console_handler = logging.StreamHandler()
        cls.console_handler.setLevel(logging.DEBUG)
        logger.addHandler(cls.console_handler)
        super(TestLogicalRouter, cls).setUpClass(*args, **kwargs)

    @classmethod
    def tearDownClass(cls, *args, **kwargs):
        logger.removeHandler(cls.console_handler)
        super(TestLogicalRouter, cls).tearDownClass(*args, **kwargs)

    def test_lr_v4_subnets(self):
        # Create Domain
        domain = Domain('my-lr-domain')
        self._vnc_lib.domain_create(domain)

        # Create Project
        project = Project('my-lr-proj', domain)
        self._vnc_lib.project_create(project)

        # Create NetworkIpam
        ipam = NetworkIpam('default-network-ipam', project, IpamType("dhcp"))
        self._vnc_lib.network_ipam_create(ipam)

        ipam = self._vnc_lib.network_ipam_read(
            ['my-lr-domain', 'my-lr-proj', 'default-network-ipam'])

        # Create subnets
        ipam_sn_v4_vn1 = IpamSubnetType(subnet=SubnetType('11.1.1.0', 24))
        ipam_sn_v6_vn1 = IpamSubnetType(subnet=SubnetType('fd11::', 120))
        ipam_sn_v4_vn2 = IpamSubnetType(subnet=SubnetType('11.1.2.0', 24))
        ipam_sn_v6_vn2 = IpamSubnetType(subnet=SubnetType('fd12::', 120))

        # Create VN my-vn-1
        vn1 = VirtualNetwork('my-vn-1', project)
        vn1.add_network_ipam(ipam,
                             VnSubnetsType([ipam_sn_v4_vn1, ipam_sn_v6_vn1]))
        self._vnc_lib.virtual_network_create(vn1)
        net_obj1 = self._vnc_lib.virtual_network_read(id=vn1.uuid)

        # Create VN my-vn-2
        vn2 = VirtualNetwork('my-vn-2', project)
        vn2.add_network_ipam(ipam,
                             VnSubnetsType([ipam_sn_v4_vn2, ipam_sn_v6_vn2]))
        self._vnc_lib.virtual_network_create(vn2)
        net_obj2 = self._vnc_lib.virtual_network_read(id=vn2.uuid)

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr_uuid = self._vnc_lib.logical_router_create(lr)

        # Create a Virtual Machine Interface belonging to my-vn-1
        id_perms = IdPermsType(enable=True)
        port_obj1 = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)
        port_obj1.uuid = port_obj1.name
        port_obj1.set_virtual_network(vn1)
        port_obj1.set_virtual_machine_interface_device_owner(
            'DEVICE_OWNER_ROUTER_INTF')
        # Assign gateway ip
        ipam_refs = net_obj1.get_network_ipam_refs()
        for ipam_ref in ipam_refs:
            subnets = ipam_ref['attr'].get_ipam_subnets()
            for subnet in subnets:
                cidr = '%s/%s' % (subnet.subnet.get_ip_prefix(),
                                  subnet.subnet.get_ip_prefix_len())
                if IPNetwork(cidr).version == 4:
                    gateway_ip = subnet.get_default_gateway()
        self._vnc_lib.virtual_machine_interface_create(port_obj1)

        # Create v4 Ip object
        ip_obj1 = InstanceIp(name=str(uuid.uuid4()),
                             instance_ip_address=gateway_ip,
                             instance_ip_family='v4')
        ip_obj1.uuid = ip_obj1.name
        ip_obj1.set_virtual_machine_interface(port_obj1)
        ip_obj1.set_virtual_network(net_obj1)
        ip_id1 = self._vnc_lib.instance_ip_create(ip_obj1)

        # Add Router Interface (test being subnet)
        lr.add_virtual_machine_interface(port_obj1)
        self._vnc_lib.logical_router_update(lr)

        # Create a Virtual Machine Interface belonging to my-vn-2
        port_obj2 = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)
        port_obj2.uuid = port_obj2.name
        port_obj2.set_virtual_network(vn2)
        port_obj2.set_virtual_machine_interface_device_owner(
            'DEVICE_OWNER_ROUTER_INTF')
        # Assign gateway ip
        ipam_refs = net_obj2.get_network_ipam_refs()
        for ipam_ref in ipam_refs:
            subnets = ipam_ref['attr'].get_ipam_subnets()
            for subnet in subnets:
                cidr = '%s/%s' % (subnet.subnet.get_ip_prefix(),
                                  subnet.subnet.get_ip_prefix_len())
                if IPNetwork(cidr).version == 4:
                    gateway_ip = subnet.get_default_gateway()
        self._vnc_lib.virtual_machine_interface_create(port_obj2)

        # Create v4 Ip object
        ip_obj2 = InstanceIp(name=str(uuid.uuid4()),
                             instance_ip_address=gateway_ip,
                             instance_ip_family='v4')
        ip_obj2.uuid = ip_obj2.name
        ip_obj2.set_virtual_machine_interface(port_obj2)
        ip_obj2.set_virtual_network(net_obj2)
        ip_id2 = self._vnc_lib.instance_ip_create(ip_obj2)

        # Add Router Interface (test being subnet)
        lr.add_virtual_machine_interface(port_obj2)
        self._vnc_lib.logical_router_update(lr)

        # TODO: Schema transformer not integrated in the tests,
        #       hence route-target refs not set yet
        # Verify Route Target Creation
        rt_refs = lr.get_route_target_refs()
        for rt_ref in rt_refs or []:
            rt_obj = self._vnc_lib.route_target_read(id=rt_ref['uuid'])
            ri_refs = rt_obj.get_routing_instance_back_refs()
            for ri_ref in ri_refs:
                ri_obj = self.vnc_lib.routing_instance_read(id=ri_ref['uuid'])
                ri_name = ri_obj.get_display_name()
                if ri_name != 'my-vn-1' and ri_name != 'my-vn-2':
                    pass

        # cleanup
        self._vnc_lib.instance_ip_delete(id=ip_id1)
        self._vnc_lib.instance_ip_delete(id=ip_id2)
        self._vnc_lib.logical_router_delete(id=lr_uuid)
        self._vnc_lib.virtual_machine_interface_delete(id=port_obj1.uuid)
        self._vnc_lib.virtual_machine_interface_delete(id=port_obj2.uuid)
        self._vnc_lib.virtual_network_delete(id=vn1.uuid)
        self._vnc_lib.virtual_network_delete(id=vn2.uuid)
        self._vnc_lib.network_ipam_delete(id=ipam.uuid)
        self._vnc_lib.project_delete(id=project.uuid)
        self._vnc_lib.domain_delete(id=domain.uuid)

    def test_lr_v6_subnets(self):
        # Create Domain
        domain = Domain('my-lr-domain')
        self._vnc_lib.domain_create(domain)

        # Create Project
        project = Project('my-lr-proj', domain)
        self._vnc_lib.project_create(project)

        # Create NetworkIpam
        ipam = NetworkIpam('default-network-ipam', project, IpamType("dhcp"))
        self._vnc_lib.network_ipam_create(ipam)

        ipam = self._vnc_lib.network_ipam_read(
            ['my-lr-domain', 'my-lr-proj', 'default-network-ipam'])

        # Create subnets
        ipam_sn_v4_vn1 = IpamSubnetType(subnet=SubnetType('11.1.1.0', 24))
        ipam_sn_v6_vn1 = IpamSubnetType(subnet=SubnetType('fd11::', 120))
        ipam_sn_v4_vn2 = IpamSubnetType(subnet=SubnetType('11.1.2.0', 24))
        ipam_sn_v6_vn2 = IpamSubnetType(subnet=SubnetType('fd12::', 120))

        # Create VN my-vn-1
        vn1 = VirtualNetwork('my-vn-1', project)
        vn1.add_network_ipam(ipam,
                             VnSubnetsType([ipam_sn_v4_vn1, ipam_sn_v6_vn1]))
        self._vnc_lib.virtual_network_create(vn1)
        net_obj1 = self._vnc_lib.virtual_network_read(id=vn1.uuid)

        # Create VN my-vn-2
        vn2 = VirtualNetwork('my-vn-2', project)
        vn2.add_network_ipam(ipam,
                             VnSubnetsType([ipam_sn_v4_vn2, ipam_sn_v6_vn2]))
        self._vnc_lib.virtual_network_create(vn2)
        net_obj2 = self._vnc_lib.virtual_network_read(id=vn2.uuid)

        # Create Logical Router
        lr = LogicalRouter('router-test-v6-%s' % self.id(), project)
        lr_uuid = self._vnc_lib.logical_router_create(lr)

        # Create a Virtual Machine Interface belonging to my-vn-1
        id_perms = IdPermsType(enable=True)
        port_obj1 = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)
        port_obj1.uuid = port_obj1.name
        port_obj1.set_virtual_network(vn1)
        port_obj1.set_virtual_machine_interface_device_owner(
            'DEVICE_OWNER_ROUTER_INTF')
        # Assign gateway ip
        ipam_refs = net_obj1.get_network_ipam_refs()
        for ipam_ref in ipam_refs:
            subnets = ipam_ref['attr'].get_ipam_subnets()
            for subnet in subnets:
                cidr = '%s/%s' % (subnet.subnet.get_ip_prefix(),
                                  subnet.subnet.get_ip_prefix_len())
                if IPNetwork(cidr).version == 6:
                    gateway_ip = subnet.get_default_gateway()
        self._vnc_lib.virtual_machine_interface_create(port_obj1)

        # Create v6 Ip object
        ip_obj1 = InstanceIp(name=str(uuid.uuid4()),
                             instance_ip_address=gateway_ip,
                             instance_ip_family='v6')
        ip_obj1.uuid = ip_obj1.name
        ip_obj1.set_virtual_machine_interface(port_obj1)
        ip_obj1.set_virtual_network(net_obj1)
        ip_id1 = self._vnc_lib.instance_ip_create(ip_obj1)

        # Add Router Interface (test being subnet)
        lr.add_virtual_machine_interface(port_obj1)
        lr_obj = self._vnc_lib.logical_router_read(id=lr_uuid)
        self._vnc_lib.logical_router_update(lr_obj)

        # Create a Virtual Machine Interface belonging to my-vn-2
        port_obj2 = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)
        port_obj2.uuid = port_obj2.name
        port_obj2.set_virtual_network(vn2)
        port_obj2.set_virtual_machine_interface_device_owner(
            'DEVICE_OWNER_ROUTER_INTF')
        # Assign gateway ip
        ipam_refs = net_obj2.get_network_ipam_refs()
        for ipam_ref in ipam_refs:
            subnets = ipam_ref['attr'].get_ipam_subnets()
            for subnet in subnets:
                cidr = '%s/%s' % (subnet.subnet.get_ip_prefix(),
                                  subnet.subnet.get_ip_prefix_len())
                if IPNetwork(cidr).version == 6:
                    gateway_ip = subnet.get_default_gateway()
        self._vnc_lib.virtual_machine_interface_create(port_obj2)

        # Create v6 Ip object
        ip_obj2 = InstanceIp(name=str(uuid.uuid4()),
                             instance_ip_address=gateway_ip,
                             instance_ip_family='v6')
        ip_obj2.uuid = ip_obj2.name
        ip_obj2.set_virtual_machine_interface(port_obj2)
        ip_obj2.set_virtual_network(net_obj2)
        ip_id2 = self._vnc_lib.instance_ip_create(ip_obj2)

        # Add Router Interface (test being subnet)
        lr.add_virtual_machine_interface(port_obj2)
        lr_obj = self._vnc_lib.logical_router_read(id=lr_uuid)
        self._vnc_lib.logical_router_update(lr_obj)

        # TODO: Schema transformer not integrated in the tests,
        #       hence route-target refs not set yet
        # Verify Route Target Creation
        rt_refs = lr.get_route_target_refs()
        for rt_ref in rt_refs or []:
            rt_obj = self._vnc_lib.route_target_read(id=rt_ref['uuid'])
            ri_refs = rt_obj.get_routing_instance_back_refs()
            for ri_ref in ri_refs:
                ri_obj = self.vnc_lib.routing_instance_read(id=ri_ref['uuid'])
                ri_name = ri_obj.get_display_name()
                if ri_name() != 'my-vn-1' and ri_name() != 'my-vn-2':
                    pass

        # cleanup
        self._vnc_lib.instance_ip_delete(id=ip_id1)
        self._vnc_lib.instance_ip_delete(id=ip_id2)
        self._vnc_lib.virtual_machine_interface_delete(id=port_obj1.uuid)
        self._vnc_lib.virtual_machine_interface_delete(id=port_obj2.uuid)
        self._vnc_lib.logical_router_delete(id=lr_uuid)
        self._vnc_lib.virtual_network_delete(id=vn1.uuid)
        self._vnc_lib.virtual_network_delete(id=vn2.uuid)
        self._vnc_lib.network_ipam_delete(id=ipam.uuid)
        self._vnc_lib.project_delete(id=project.uuid)
        self._vnc_lib.domain_delete(id=domain.uuid)

    def test_route_table_prefixes(self):
        """
        UT to verify CEM-22625.

        API server to allow applying two network routes (same prefix,
        different next-hops) to the same Virtual Network.
        """
        rt = RouteTable("rt1")
        routes = RouteTableType()
        route1 = RouteType(prefix="1.1.1.1/0", next_hop="10.10.10.10",
                           next_hop_type="ip-address")
        route2 = RouteType(prefix="1.1.1.1/0", next_hop="20.20.20.20",
                           next_hop_type="ip-address")
        routes.add_route(route1)
        routes.add_route(route2)
        rt.set_routes(routes)
        self._vnc_lib.route_table_create(rt)

        routes.delete_route(route2)
        route2 = RouteType(prefix="1.1.1.2/0", next_hop="20.20.20.20",
                           next_hop_type="ip-address")
        routes.add_route(route2)
        rt.set_routes(routes)
        self._vnc_lib.route_table_update(rt)

        routes.delete_route(route1)
        routes.delete_route(route2)

    def test_vm_port_not_added_to_lr(self):
        project = self._vnc_lib.project_read(
            ['default-domain', 'default-project'])
        ipam = self._vnc_lib.network_ipam_read(
            ['default-domain', 'default-project', 'default-network-ipam'])

        # Create subnets
        ipam_sn_v4_vn = IpamSubnetType(subnet=SubnetType('11.1.1.0', 24))

        # Create VN my-vn
        vn = VirtualNetwork('%s-vn' % self.id(), project)
        vn.add_network_ipam(ipam, VnSubnetsType([ipam_sn_v4_vn]))
        self._vnc_lib.virtual_network_create(vn)
        net_obj = self._vnc_lib.virtual_network_read(id=vn.uuid)

        # Create v4 Ip object
        ip_obj = InstanceIp(name=str(uuid.uuid4()), instance_ip_family='v4')
        ip_obj.uuid = ip_obj.name

        # Create VM
        vm_inst_obj = VirtualMachine(str(uuid.uuid4()))
        vm_inst_obj.uuid = vm_inst_obj.name
        self._vnc_lib.virtual_machine_create(vm_inst_obj)

        id_perms = IdPermsType(enable=True)
        vm_port_obj = VirtualMachineInterface(
            str(uuid.uuid4()), vm_inst_obj, id_perms=id_perms)
        vm_port_obj.uuid = vm_port_obj.name
        vm_port_obj.set_virtual_network(vn)
        ip_obj.set_virtual_machine_interface(vm_port_obj)
        ip_obj.set_virtual_network(net_obj)
        self._vnc_lib.virtual_machine_interface_create(vm_port_obj)

        self._vnc_lib.instance_ip_create(ip_obj)

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        self._vnc_lib.logical_router_create(lr)

        # Add Router Interface
        lr.add_virtual_machine_interface(vm_port_obj)
        with ExpectedException(RefsExistError):
            self._vnc_lib.logical_router_update(lr)
        lr.del_virtual_machine_interface(vm_port_obj)

        # Create Port
        port_obj = self.create_port(project, net_obj)
        lr.add_virtual_machine_interface(port_obj)
        self._vnc_lib.logical_router_update(lr)
        with ExpectedException(BadRequest):
            port_obj.add_virtual_machine(vm_inst_obj)
            self._vnc_lib.virtual_machine_interface_update(port_obj)
        self._vnc_lib.logical_router_delete(id=lr.uuid)

    def create_port(self, project, vn):
        # Create v4 Ip object
        ip_obj = InstanceIp(name=str(uuid.uuid4()), instance_ip_family='v4')
        ip_obj.uuid = ip_obj.name

        # Create Port
        id_perms = IdPermsType(enable=True)
        port_obj = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)
        port_obj.uuid = port_obj.name
        port_obj.set_virtual_network(vn)
        ip_obj.set_virtual_machine_interface(port_obj)
        ip_obj.set_virtual_network(vn)
        self._vnc_lib.virtual_machine_interface_create(port_obj)

        self._vnc_lib.instance_ip_create(ip_obj)
        return port_obj

    def test_same_network_not_attached_to_lr(self):
        project = self._vnc_lib.project_read(
            ['default-domain', 'default-project'])
        ipam = self._vnc_lib.network_ipam_read(
            ['default-domain', 'default-project', 'default-network-ipam'])

        # Create subnets
        ipam_sn_v4_vn = IpamSubnetType(subnet=SubnetType('11.1.1.0', 24))

        # Create VN my-vn
        vn = VirtualNetwork('%s-vn' % self.id(), project)
        vn.add_network_ipam(ipam, VnSubnetsType([ipam_sn_v4_vn]))
        self._vnc_lib.virtual_network_create(vn)
        net_obj = self._vnc_lib.virtual_network_read(id=vn.uuid)

        # Create v4 Ip object
        ip_obj = InstanceIp(name=str(uuid.uuid4()), instance_ip_family='v4')
        ip_obj.uuid = ip_obj.name

        # Create Port
        port_obj = self.create_port(project, net_obj)

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr.set_logical_router_type('snat-routing')
        self._vnc_lib.logical_router_create(lr)

        # Add Router Interface
        lr.add_virtual_machine_interface(port_obj)
        self._vnc_lib.logical_router_update(lr)

        # set router_external
        net_obj.set_router_external(True)
        self._vnc_lib.virtual_network_update(net_obj)

        with ExpectedException(BadRequest):
            lr.add_virtual_network(net_obj)
            self._vnc_lib.logical_router_update(lr)
        lr.del_virtual_network(net_obj)

        lr.del_virtual_machine_interface(port_obj)
        self._vnc_lib.logical_router_update(lr)
        lr.add_virtual_network(net_obj)
        self._vnc_lib.logical_router_update(lr)

        # Create Port
        port_obj = self.create_port(project, net_obj)
        with ExpectedException(BadRequest):
            lr.add_virtual_machine_interface(port_obj)
            self._vnc_lib.logical_router_update(lr)
        self._vnc_lib.logical_router_delete(id=lr.uuid)

    def test_vxlan_routing_for_internal_vn(self):
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr = self._vnc_lib.logical_router_read(id=lr_uuid)

        # Check to see whether internal VN for VxLAN Routing is created.
        int_vn_name = get_lr_internal_vn_name(lr_uuid)
        int_vn_fqname = ['default-domain', 'default-project', int_vn_name]
        try:
            self._vnc_lib.virtual_network_read(fq_name=int_vn_fqname)
        except NoIdError as e:
            # Invisible objects do not come up in read
            # calls but throws up a exception saying the
            # object is invisible but cannot be read, confirming
            # the presence of the object. Hack!
            if "This object is not visible" not in str(e):
                assert(False)

        # Check to see if deleting the VN deletes the internal VN
        # that was created.
        self._vnc_lib.logical_router_delete(id=lr_uuid)
        try:
            self._vnc_lib.virtual_network_read(fq_name=int_vn_fqname)
            self.fail("Logical router internal virtual network was not "
                      "removed")
        except NoIdError:
            pass

        # Check to see if we are able to disable VxLAN Routing
        # after LR is deleted in the project.
        project.set_vxlan_routing(False)
        self._vnc_lib.project_update(project)

    def test_vxlan_create_for_lr(self):
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr.set_vxlan_network_identifier('5000')
        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr = self._vnc_lib.logical_router_read(id=lr_uuid)
        vxlan_id = lr.get_vxlan_network_identifier()
        self.assertEqual(vxlan_id, '5000')

        int_vn_name = get_lr_internal_vn_name(lr_uuid)
        int_vn_fqname = ['default-domain', 'default-project', int_vn_name]

        self.assertEqual(':'.join(int_vn_fqname) + "_vxlan",
                         mock_zk.get_vn_from_id(int(vxlan_id)))
        self._vnc_lib.logical_router_delete(id=lr_uuid)

    def test_vxlan_shared_across_lrs(self):
        """Two LRs created with the same VNI should both succeed."""
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create LR1 with VNI 5006
        lr1 = LogicalRouter('router-shared-v4-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5006')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        # Create LR2 with the same VNI 5006 — should succeed
        lr2 = LogicalRouter('router-shared-v4-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5006')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        # Read back both and verify VNI
        lr1_read = self._vnc_lib.logical_router_read(id=lr1_uuid)
        self.assertEqual(lr1_read.get_vxlan_network_identifier(), '5006')

        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5006')

        # Verify ZK: VNI 5006 is allocated
        self.assertIsNotNone(mock_zk.get_vn_from_id(5006))

        # cleanup
        self._vnc_lib.logical_router_delete(id=lr2_uuid)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

    def test_vxlan_deletion_transfers_ownership(self):
        """Deleting one LR transfers ZK VNI ownership to the surviving LR.

        After the last LR sharing the VNI is deleted, the VNI is freed.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create LR1 with VNI 5020
        lr1 = LogicalRouter('router-delxfer-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5020')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        # Create LR2 with the same VNI 5020
        lr2 = LogicalRouter('router-delxfer-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5020')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        # Delete LR1
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

        # ZK VNI should still be held (not freed)
        self.assertIsNotNone(mock_zk.get_vn_from_id(5020))

        # ZK owner should now be LR2's internal VN
        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)
        int_vn_fqname_lr2 = ['default-domain', 'default-project',
                             int_vn_name_lr2]
        self.assertIn(int_vn_name_lr2, mock_zk.get_vn_from_id(5020))

        # LR2 should still be readable with VNI 5020
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5020')

        # Delete LR2 (last LR with this VNI)
        self._vnc_lib.logical_router_delete(id=lr2_uuid)

        # VNI should now be freed — no longer owned by LR2
        self.assertNotEqual(':'.join(int_vn_fqname_lr2) + "_vxlan",
                            mock_zk.get_vn_from_id(5020))

    def test_vxlan_vn_lr_collision_still_blocked(self):
        """A VN trying to claim a VNI already used by an LR gets BadRequest.

        Even though LR-to-LR VNI sharing is allowed, VN-to-LR collision
        is still rejected because VN fq_names don't carry the LR marker.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)

        # Create LR with VNI 5010
        lr = LogicalRouter('router-collision-%s' % self.id(), project)
        lr.set_vxlan_network_identifier('5010')
        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)

        # Create a VN with the same VNI — should fail
        vn = VirtualNetwork('%s-collision-vn' % self.id(), project)
        vn.set_virtual_network_properties(
            VirtualNetworkType(vxlan_network_identifier=5010))

        with ExpectedException(BadRequest):
            self._vnc_lib.virtual_network_create(vn)

        # cleanup
        self._vnc_lib.logical_router_delete(id=lr_uuid)

    def test_vxlan_update_for_lr(self):
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr.set_vxlan_network_identifier('5001')
        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr_read = self._vnc_lib.logical_router_read(id=lr_uuid)
        vxlan_id = lr_read.get_vxlan_network_identifier()
        self.assertEqual(vxlan_id, '5001')

        lr.set_vxlan_network_identifier('5002')
        self._vnc_lib.logical_router_update(lr)
        lr_read = self._vnc_lib.logical_router_read(id=lr_uuid)
        vxlan_id = lr_read.get_vxlan_network_identifier()
        self.assertEqual(vxlan_id, '5002')

        int_vn_name = get_lr_internal_vn_name(lr_uuid)
        int_vn_fqname = ['default-domain', 'default-project', int_vn_name]

        self.assertEqual(':'.join(int_vn_fqname) + "_vxlan",
                         mock_zk.get_vn_from_id(int(vxlan_id)))

        self._vnc_lib.logical_router_delete(id=lr_uuid)

    def test_vxlan_update_shared_across_lrs(self):
        """LR2 updating its VNI to match LR1's should succeed (LR-LR sharing).

        Replaces the old test_vxlan_update_failure_for_lr which expected
        BadRequest. Under the new behavior, LR-to-LR VNI sharing is allowed.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create LR1 with VNI 5003
        lr1 = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5003')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)
        lr1_read = self._vnc_lib.logical_router_read(id=lr1_uuid)
        self.assertEqual(lr1_read.get_vxlan_network_identifier(), '5003')

        # Create LR2 with VNI 5004
        lr2 = LogicalRouter('router-test-v4-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5004')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5004')

        # Update LR2 to VNI 5003 — should succeed (LR-LR sharing)
        lr2.set_vxlan_network_identifier('5003')
        self._vnc_lib.logical_router_update(lr2)

        # Read back LR2 and verify VNI updated
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5003')

        # Verify ZK: VNI 5003 is still allocated
        self.assertIsNotNone(mock_zk.get_vn_from_id(5003))

        # Verify ZK: VNI 5004 is freed (no other LR uses it)
        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)
        int_vn_fqname_lr2 = ['default-domain', 'default-project',
                             int_vn_name_lr2]
        self.assertNotEqual(':'.join(int_vn_fqname_lr2) + "_vxlan",
                            mock_zk.get_vn_from_id(5004))

        # cleanup
        self._vnc_lib.logical_router_delete(id=lr2_uuid)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

    def test_vxlan_three_lrs_shared(self):
        """Three LRs sharing the same VNI — VNI survives until last deleted.

        Exercises the _other_lrs_using_vxlan scan with 3+ LRs sharing a
        single VNI. After deleting LRs one-by-one, the VNI must stay
        allocated until the very last sharer is removed.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create LR-1, LR-2, LR-3 all with VNI 5030
        lr1 = LogicalRouter('router-3share-%s-1' % self.id(), project)
        lr1.set_vxlan_network_identifier('5030')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        lr2 = LogicalRouter('router-3share-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5030')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        lr3 = LogicalRouter('router-3share-%s-3' % self.id(), project)
        lr3.set_vxlan_network_identifier('5030')
        lr3.set_logical_router_type('vxlan-routing')
        lr3_uuid = self._vnc_lib.logical_router_create(lr3)

        # Verify all three read back VNI 5030
        for lr_uuid in (lr1_uuid, lr2_uuid, lr3_uuid):
            lr_read = self._vnc_lib.logical_router_read(id=lr_uuid)
            self.assertEqual(lr_read.get_vxlan_network_identifier(), '5030')

        # VNI 5030 should be allocated in ZK
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5030),
            "VNI 5030 should be allocated after creating 3 LRs")

        # Delete LR-1 — VNI 5030 should survive (LR-2 and LR-3 still use it)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5030),
            "VNI 5030 should still be allocated after deleting LR-1")

        # Delete LR-2 — VNI 5030 should survive (LR-3 still uses it)
        self._vnc_lib.logical_router_delete(id=lr2_uuid)
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5030),
            "VNI 5030 should still be allocated after deleting LR-2")

        # After deleting LR-2, ZK owner should be LR-3's internal VN
        int_vn_name_lr3 = get_lr_internal_vn_name(lr3_uuid)
        self.assertIn(
            int_vn_name_lr3, mock_zk.get_vn_from_id(5030),
            "VNI 5030 owner should be LR-3 after LR-1 and LR-2 deleted")

        # Delete LR-3 (last sharer) — VNI 5030 should be freed
        int_vn_fqname_lr3 = ['default-domain', 'default-project',
                             int_vn_name_lr3]
        self._vnc_lib.logical_router_delete(id=lr3_uuid)
        self.assertNotEqual(
            ':'.join(int_vn_fqname_lr3) + "_vxlan",
            mock_zk.get_vn_from_id(5030),
            "VNI 5030 should be freed after last LR deleted")

    def test_vxlan_update_away_from_shared(self):
        """Updating one LR away from a shared VNI keeps old VNI for survivor.

        LR-1 and LR-2 share VNI 5040. LR-1 updates to VNI 5041.
        VNI 5040 must stay allocated for LR-2, and VNI 5041 must be
        allocated for LR-1.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create LR-1 and LR-2 both with VNI 5040
        lr1 = LogicalRouter('router-updaway-%s-1' % self.id(), project)
        lr1.set_vxlan_network_identifier('5040')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        lr2 = LogicalRouter('router-updaway-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5040')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        # Both should read back VNI 5040
        lr1_read = self._vnc_lib.logical_router_read(id=lr1_uuid)
        self.assertEqual(lr1_read.get_vxlan_network_identifier(), '5040')
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5040')

        # Update LR-1 to VNI 5041
        lr1.set_vxlan_network_identifier('5041')
        self._vnc_lib.logical_router_update(lr1)

        # LR-1 should now have VNI 5041
        lr1_read = self._vnc_lib.logical_router_read(id=lr1_uuid)
        self.assertEqual(lr1_read.get_vxlan_network_identifier(), '5041')

        # LR-2 should still have VNI 5040
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5040')

        # VNI 5040 should still be allocated (LR-2 uses it)
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5040),
            "VNI 5040 should still be allocated — LR-2 still uses it")

        # ZK owner of VNI 5040 should be LR-2's internal VN
        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)
        self.assertIn(
            int_vn_name_lr2, mock_zk.get_vn_from_id(5040),
            "VNI 5040 ZK owner should be LR-2 after LR-1 updated away")

        # VNI 5041 should be allocated (LR-1 uses it)
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5041),
            "VNI 5041 should be allocated — LR-1 now uses it")

        # ZK owner of VNI 5041 should be LR-1's internal VN
        int_vn_name_lr1 = get_lr_internal_vn_name(lr1_uuid)
        self.assertIn(
            int_vn_name_lr1, mock_zk.get_vn_from_id(5041),
            "VNI 5041 ZK owner should be LR-1 after update")

        # cleanup — delete LR-2 then LR-1
        self._vnc_lib.logical_router_delete(id=lr2_uuid)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

    def test_vxlan_cross_project_sharing(self):
        """Two LRs in different projects can share the same VNI.

        Tests that the global dbe_list scan in _other_lrs_using_vxlan
        works across project boundaries.
        """
        # Create two projects under default-domain
        domain = self._vnc_lib.domain_read(fq_name=['default-domain'])

        proj_a = Project('proj-cross-a-%s' % self.id(), domain)
        proj_a.set_vxlan_routing(True)
        self._vnc_lib.project_create(proj_a)

        proj_b = Project('proj-cross-b-%s' % self.id(), domain)
        proj_b.set_vxlan_routing(True)
        self._vnc_lib.project_create(proj_b)

        mock_zk = self._api_server._db_conn._zk_db

        # Create LR-A in proj-cross-a with VNI 5050
        lr_a = LogicalRouter('router-cross-a-%s' % self.id(), proj_a)
        lr_a.set_vxlan_network_identifier('5050')
        lr_a.set_logical_router_type('vxlan-routing')
        lr_a_uuid = self._vnc_lib.logical_router_create(lr_a)

        # Create LR-B in proj-cross-b with VNI 5050 — should succeed
        lr_b = LogicalRouter('router-cross-b-%s' % self.id(), proj_b)
        lr_b.set_vxlan_network_identifier('5050')
        lr_b.set_logical_router_type('vxlan-routing')
        lr_b_uuid = self._vnc_lib.logical_router_create(lr_b)

        # Both should read back VNI 5050
        lr_a_read = self._vnc_lib.logical_router_read(id=lr_a_uuid)
        self.assertEqual(lr_a_read.get_vxlan_network_identifier(), '5050')
        lr_b_read = self._vnc_lib.logical_router_read(id=lr_b_uuid)
        self.assertEqual(lr_b_read.get_vxlan_network_identifier(), '5050')

        # VNI 5050 should be allocated
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5050),
            "VNI 5050 should be allocated with cross-project LRs")

        # Delete LR-A — VNI 5050 should survive (LR-B still uses it)
        self._vnc_lib.logical_router_delete(id=lr_a_uuid)
        self.assertIsNotNone(
            mock_zk.get_vn_from_id(5050),
            "VNI 5050 should still be allocated after deleting LR-A")

        # ZK owner should now be LR-B's internal VN
        int_vn_name_lr_b = get_lr_internal_vn_name(lr_b_uuid)
        proj_b_name = proj_b.get_fq_name()[1]
        int_vn_fqname_lr_b = ['default-domain', proj_b_name,
                              int_vn_name_lr_b]
        self.assertIn(
            int_vn_name_lr_b, mock_zk.get_vn_from_id(5050),
            "VNI 5050 ZK owner should be LR-B after LR-A deleted")

        # Delete LR-B (last sharer) — VNI 5050 should be freed
        self._vnc_lib.logical_router_delete(id=lr_b_uuid)
        self.assertNotEqual(
            ':'.join(int_vn_fqname_lr_b) + "_vxlan",
            mock_zk.get_vn_from_id(5050),
            "VNI 5050 should be freed after last LR deleted")

        # cleanup projects
        self._vnc_lib.project_delete(id=proj_a.uuid)
        self._vnc_lib.project_delete(id=proj_b.uuid)

    def test_vxlan_deallocate_for_lr(self):
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        # Create Logical Router
        lr = LogicalRouter('router-test-v4-%s' % self.id(), project)
        lr.set_vxlan_network_identifier('5005')
        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr = self._vnc_lib.logical_router_read(id=lr_uuid)
        vxlan_id = lr.get_vxlan_network_identifier()
        self.assertEqual(vxlan_id, '5005')

        int_vn_name = get_lr_internal_vn_name(lr_uuid)
        int_vn_fqname = ['default-domain', 'default-project', int_vn_name]

        self._vnc_lib.logical_router_delete(id=lr_uuid)
        self.assertNotEqual(':'.join(int_vn_fqname) + "_vxlan",
                            mock_zk.get_vn_from_id(int(vxlan_id)))

    def test_change_from_vxlan_to_snat(self):
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        # Create Logical Router enabled for VxLAN.
        lr = LogicalRouter('router-test-vxlan-to-snat-%s' %
                           (self.id()), project)

        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr = self._vnc_lib.logical_router_read(id=lr_uuid)
        logger.debug('Created Logical Router ')

        lr.set_logical_router_type('snat-routing')
        with ExpectedException(BadRequest):
            self._vnc_lib.logical_router_update(lr)

        logger.debug('PASS - Could not update LR from VXLAN to SNAT')

    def test_change_from_snat_to_vxlan(self):
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        # Create Logical Router enabled for SNAT.
        lr = LogicalRouter(
            'router-test-snat-to-vxlan-%s'
            % (self.id()), project)

        lr.set_logical_router_type('snat-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr = self._vnc_lib.logical_router_read(id=lr_uuid)
        logger.debug('Created Logical Router ')

        lr.set_logical_router_type('vxlan-routing')
        with ExpectedException(BadRequest):
            self._vnc_lib.logical_router_update(lr)

        logger.debug('PASS: Could not update LR from SNAT to VXLAN')

    def test_delete_lr_missing_vn_refs(self):
        # Get Project Ref
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        lr = LogicalRouter(
            'router-test-missing_vn_refs-%s'
            % (self.id()), project)

        lr.set_logical_router_type('vxlan-routing')
        lr_uuid = self._vnc_lib.logical_router_create(lr)
        lr = self._vnc_lib.logical_router_read(id=lr_uuid)
        logger.debug('Created Logical Router ')

        # Create a VN Object
        vn = VirtualNetwork('%s-vn' % self.id(), project)
        self._vnc_lib.virtual_network_create(vn)
        # Create a Virtual Machine Interface that does not have VN Ref
        id_perms = IdPermsType(enable=True)
        vmi_no_vn_ref = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)

        vmi_no_vn_ref.set_virtual_network(vn)
        vmi_uuid = self._vnc_lib.virtual_machine_interface_create(
            vmi_no_vn_ref)
        # Do not associate VN Ref to VMI and create
        lr.add_virtual_machine_interface(vmi_no_vn_ref)
        self._vnc_lib.logical_router_update(lr)
        vmi_obj = self._vnc_lib.virtual_machine_interface_read(id=vmi_uuid)
        vn_refs = vmi_obj.get_virtual_network_refs()
        vn_uuid = vn_refs[0]['uuid']
        self._vnc_lib.ref_update(
            'virtual_machine_interface', vmi_uuid,
            'virtual_network', vn_uuid, None, 'DELETE')
        vmi_obj = self._vnc_lib.virtual_machine_interface_read(id=vmi_uuid)
        vn_refs = vmi_obj.get_virtual_network_refs()
        self.assertIsNone(vn_refs)

        # Create a VN Object
        vn2 = VirtualNetwork('%s-vn2' % self.id(), project)
        self._vnc_lib.virtual_network_create(vn2)
        # Create a Virtual Machine Interface that does not have VN Ref
        vmi_no_vn_ref_2 = VirtualMachineInterface(
            str(uuid.uuid4()), parent_obj=project, id_perms=id_perms)

        vmi_no_vn_ref_2.set_virtual_network(vn2)
        self._vnc_lib.virtual_machine_interface_create(
            vmi_no_vn_ref_2)
        # Do not associate VN Ref to VMI and create
        lr.add_virtual_machine_interface(vmi_no_vn_ref_2)
        self._vnc_lib.logical_router_update(lr)
        # Deleting directly from api-server as api server
        # will not allow deletion
        self._vnc_lib.logical_router_delete(id=lr.uuid)

    def test_shared_vni_both_lrs_get_own_internal_vn(self):
        """Both LRs sharing a VNI must each have their own internal VN.

        This is the HA/ECMP requirement — each LR is independent with
        its own VXLAN wiring, sharing only the VNI for the same L3
        routing domain.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)

        # Create LR1 with VNI 5040
        lr1 = LogicalRouter('router-dualvn-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5040')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        # Create LR2 with the same VNI 5040
        lr2 = LogicalRouter('router-dualvn-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5040')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        # Both LRs should have their own internal VN
        int_vn_name_lr1 = get_lr_internal_vn_name(lr1_uuid)
        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)

        # Internal VN names must be different (based on LR UUID)
        self.assertNotEqual(int_vn_name_lr1, int_vn_name_lr2)

        # Both internal VNs must exist in the DB
        int_vn_fqname_lr1 = ['default-domain', 'default-project',
                             int_vn_name_lr1]
        int_vn_fqname_lr2 = ['default-domain', 'default-project',
                             int_vn_name_lr2]

        # Read both — should not raise NoIdError
        vn1_uuid = self._vnc_lib.fq_name_to_id(
            'virtual-network', int_vn_fqname_lr1)
        vn2_uuid = self._vnc_lib.fq_name_to_id(
            'virtual-network', int_vn_fqname_lr2)
        self.assertIsNotNone(vn1_uuid)
        self.assertIsNotNone(vn2_uuid)
        self.assertNotEqual(vn1_uuid, vn2_uuid)

        # Both LRs should have a virtual_network_ref to their own internal VN
        lr1_read = self._vnc_lib.logical_router_read(id=lr1_uuid)
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)

        lr1_vn_refs = {ref['uuid'] for ref in
                       lr1_read.get_virtual_network_refs() or []}
        lr2_vn_refs = {ref['uuid'] for ref in
                       lr2_read.get_virtual_network_refs() or []}
        self.assertIn(vn1_uuid, lr1_vn_refs)
        self.assertIn(vn2_uuid, lr2_vn_refs)

        # Cleanup
        self._vnc_lib.logical_router_delete(id=lr2_uuid)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

    def test_shared_vni_delete_non_owner_preserves_other(self):
        """Deleting the non-ZK-owner LR cleans up its VN, leaves other intact.

        LR1 creates first -> owns ZK entry. LR2 creates second -> has its
        own internal VN but doesn't own the ZK slot. Deleting LR2 should
        remove LR2's internal VN without affecting LR1's VN or the ZK entry.
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        lr1 = LogicalRouter('router-delnonown-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5041')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        lr2 = LogicalRouter('router-delnonown-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5041')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        int_vn_name_lr1 = get_lr_internal_vn_name(lr1_uuid)
        int_vn_fqname_lr1 = ['default-domain', 'default-project',
                             int_vn_name_lr1]
        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)

        # ZK should be owned by LR1's internal VN
        zk_owner = mock_zk.get_vn_from_id(5041)
        self.assertIn(int_vn_name_lr1, zk_owner)

        # Delete LR2 (non-ZK-owner)
        self._vnc_lib.logical_router_delete(id=lr2_uuid)

        # LR1's internal VN should still exist
        vn1_uuid = self._vnc_lib.fq_name_to_id(
            'virtual-network', int_vn_fqname_lr1)
        self.assertIsNotNone(vn1_uuid)

        # LR2's internal VN should be gone
        with ExpectedException(NoIdError):
            self._vnc_lib.fq_name_to_id(
                'virtual-network',
                ['default-domain', 'default-project', int_vn_name_lr2])

        # ZK should still be owned by LR1
        zk_owner_after = mock_zk.get_vn_from_id(5041)
        self.assertIn(int_vn_name_lr1, zk_owner_after)

        # LR1 should still be functional
        lr1_read = self._vnc_lib.logical_router_read(id=lr1_uuid)
        self.assertEqual(lr1_read.get_vxlan_network_identifier(), '5041')

        # Cleanup
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

    def test_shared_vni_delete_owner_transfers_to_other_vn(self):
        """Deleting the ZK-owner LR transfers ownership to the other LR's VN.

        LR1 owns ZK. Delete LR1 -> ZK ownership should transfer to LR2's
        internal VN (not just to LR2 abstractly -- to LR2's actual VN
        fq_name in ZK).
        """
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        lr1 = LogicalRouter('router-delown-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5042')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        lr2 = LogicalRouter('router-delown-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5042')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)
        int_vn_fqname_lr2 = ['default-domain', 'default-project',
                             int_vn_name_lr2]

        # Delete LR1 (ZK owner)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

        # ZK should now be owned by LR2's internal VN
        zk_owner = mock_zk.get_vn_from_id(5042)
        self.assertIsNotNone(zk_owner,
                             "VNI 5042 should still be allocated after "
                             "deleting one of two sharing LRs")
        self.assertIn(int_vn_name_lr2, zk_owner)

        # LR2's internal VN should still exist
        vn2_uuid = self._vnc_lib.fq_name_to_id(
            'virtual-network', int_vn_fqname_lr2)
        self.assertIsNotNone(vn2_uuid)

        # LR2 should be fully readable
        lr2_read = self._vnc_lib.logical_router_read(id=lr2_uuid)
        self.assertEqual(lr2_read.get_vxlan_network_identifier(), '5042')

        # Cleanup — delete LR2 (now the sole owner)
        self._vnc_lib.logical_router_delete(id=lr2_uuid)

        # VNI should be freed
        self.assertNotEqual(':'.join(int_vn_fqname_lr2) + '_vxlan',
                            mock_zk.get_vn_from_id(5042))

    def test_shared_vni_delete_both_cleans_up(self):
        """Deleting both LRs sharing a VNI frees the VNI completely."""
        project = self._vnc_lib.project_read(fq_name=['default-domain',
                                                      'default-project'])
        project.set_vxlan_routing(True)
        self._vnc_lib.project_update(project)
        mock_zk = self._api_server._db_conn._zk_db

        lr1 = LogicalRouter('router-delboth-%s' % self.id(), project)
        lr1.set_vxlan_network_identifier('5043')
        lr1.set_logical_router_type('vxlan-routing')
        lr1_uuid = self._vnc_lib.logical_router_create(lr1)

        lr2 = LogicalRouter('router-delboth-%s-2' % self.id(), project)
        lr2.set_vxlan_network_identifier('5043')
        lr2.set_logical_router_type('vxlan-routing')
        lr2_uuid = self._vnc_lib.logical_router_create(lr2)

        int_vn_name_lr1 = get_lr_internal_vn_name(lr1_uuid)
        int_vn_name_lr2 = get_lr_internal_vn_name(lr2_uuid)

        # Delete both
        self._vnc_lib.logical_router_delete(id=lr2_uuid)
        self._vnc_lib.logical_router_delete(id=lr1_uuid)

        # Both internal VNs should be gone
        with ExpectedException(NoIdError):
            self._vnc_lib.fq_name_to_id(
                'virtual-network',
                ['default-domain', 'default-project', int_vn_name_lr1])
        with ExpectedException(NoIdError):
            self._vnc_lib.fq_name_to_id(
                'virtual-network',
                ['default-domain', 'default-project', int_vn_name_lr2])

        # ZK VNI should be freed (not owned by either)
        zk_owner = mock_zk.get_vn_from_id(5043)
        if zk_owner is not None:
            self.assertNotIn(int_vn_name_lr1, zk_owner)
            self.assertNotIn(int_vn_name_lr2, zk_owner)
