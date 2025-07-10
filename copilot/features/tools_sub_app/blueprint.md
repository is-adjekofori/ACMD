# 🧰 Tools Inventory Sub-Application

##  Goal

Create a tools management sub-application that handles **tools inventory tracking** and **transaction flow** for the Airframe 40EW unit.

---

##  Core Users

- **Commanding Officer** of the Airframe 40EW unit
- **Personnel** known as *Doc-chiefs*

---

## Key Features

###  Role Management
- Multi-role management structure with clearly defined **Admin** and **Personnel** roles.

###  Inventory Bookkeeping
- Record information about each **tool item**:
  - Tool name
  - Tool image
  - Amount in stock
  - Amount out of stock
  - Amount due for return
  - Amount collected

- Record **per-item details**:
  - Serial number
  - Inventory location
  - Service condition

###  Inventory Transactions
- Issue tools to collectors and track:
  - Collector identity
  - Collected item
  - Return due date
- Notifications for **overdue returns**
- Complete return cycles and record:
  - Returner identity
  - Item condition
  - Return date and time
  - Signature (digital or physical)

###  Collector Identity Management
- Maintain collector records including:
  - Full name
  - Service number
  - Email address
  - Phone number
  - Fingerprint (for biometric verification)

###  Activity Logging
- Log all activity across the inventory module:
  - User actions
  - Transactions
  - Modifications

###  External Device Compatibility
- Support for:
  - **Barcode readers** (for item identification)
  - **Fingerprint scanners** (for collector verification)

---

##  User Roles and Permissions

###  Commanding Officer
- **Seed user**: Has default **admin access**
- Inherits all permissions of the **Personnel role**

###  Admin Role
- Manage personnel:
  - Add
  - Suspend
  - Remove
- Inherits all **Personnel permissions**

###  Personnel Role
- Ground officers responsible for:
  - Managing the tool inventory
  - Overseeing transaction cycles
  - Bookkeeping and records
- Manage collectors:
  - Add
  - Suspend
  - Remove
  - Verify using biometric readers

---

