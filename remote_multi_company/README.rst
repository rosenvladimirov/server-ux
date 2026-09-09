.. image:: https://img.shields.io/badge/licence-AGPL--3-blue.svg
   :target: http://www.gnu.org/licenses/agpl-3.0-standalone.html
   :alt: License: AGPL-3

====================
Remote Multi Company
====================

Use partners and product from remote system, or export or import sale orders or purchase orders.

Installation
============

To install this module, you need to:

#. Goto application found it and install, edit the odoo config file and enter data for remote server.

Configuration
=============

To configure this module, you need to:

#. Open the odoo config file and add the follow lines:

* remote_host = server name or ip address
* remote_port = 443 or 80

Go to in company form setting and enter the user and password for remote server access and choice database.

Usage
=====

To use this module, you need to:

#. Go to Sale Order create new order and save, after from action menu choice: Import from Remote Purchase Order.
Enter the PO number from remote database and push on Import button.

#. Go to Purchase Order create a new and save, after from action menu choice: Import from Remote Sale Order.
Enter the SO number from remote database and push on Import button.

.. image:: https://odoo-community.org/website/image/ir.attachment/5784_f2813bd/datas
   :alt: Try me on Runbot
   :target: https://runbot.odoo-community.org/runbot/{repo_id}/{branch}

.. repo_id is available in https://github.com/OCA/maintainer-tools/blob/master/tools/repos_with_ids.txt
.. branch is "8.0" for example

Known issues / Roadmap
======================

* Add support for invoices and pickings to export and import lot/sn in detail operation.

Bug Tracker
===========

Bugs are tracked on `GitHub Issues
<https://github.com/rosenvladimirov/{project_repo}/issues>`_. In case of trouble, please
check there if your issue has already been reported. If you spotted it first,
help us smash it by providing detailed and welcomed feedback.

Credits
=======

Images
------

* Odoo Community Association: `Icon <https://github.com/rosenvladimirov/maintainer-tools/blob/master/template/module/static/description/icon.svg>`_.

Contributors
------------

* Rosen Vladimirov <vladimirov.rosen@gmail.com>
* Toma Tomov <t.tomov@globalone.bg>

Funders
-------

The development of this module has been financially supported by:

* BioPrint Ltd.
* GlobalOne Ltd.

Maintainer
----------

.. image:: https://odoo-community.org/logo.png
   :alt: Odoo Community Association
   :target: https://odoo-community.org

This module is maintained by the OCA.

OCA, or the Odoo Community Association, is a nonprofit organization whose
mission is to support the collaborative development of Odoo features and
promote its widespread use.

To contribute to this module, please visit https://odoo-community.org.
