**🇲🇾 Malaysia LHDN E-Invoicing – A Frappe ERPNext App**

A Frappe ERPNext app designed to help businesses in Malaysia comply with LHDN e-Invoicing regulations,
 supporting both versions of the standard.

**🚀 Features**

✅ Compliance with LHDN E-Invoicing for Version 1.0 and Version 1.1

✅ Seamless integration with LHDN APIs for integration, submission, validation & cancellation

✅ Secure digital certificate management for Version 1.1 and XML signing for both versions

✅ Automatic access token retrieval & renewal

✅ Support for a wide range of document types:

    Standard Invoices
    Credit Notes
    Debit Notes
    Refund Notes
    Self-Billed Invoices
    Self-Billed Credit Notes
    Self-Billed Debit Notes
    Self-Billed Refund Notes

✅ QR Code generation and attachment to invoices

✅ Automatic submission to LHDN for both submission and validation

✅ Comprehensive success logging and error handling for audit trails

✅ Reports comparing ERPNext invoices with LHDN portal statistics

✅ Integrated LHDN Dashboard System for real-time insights and monitoring

**🧾 Invoice Consolidation Support:**

✅ Merge multiple standard Sales Invoices into one consolidated invoice

✅ Generate valid XML for consolidated invoice and submit it to LHDN as a standard invoice

✅ Automatically assign QR code and attach it to the consolidated invoice

✅ Track source invoice references via a link field for complete audit traceability

**🔹 Compatibility**

🌐 ERPNext Versions: 15 and 16 ( future release tested for verison 16 )


# Get the app from GitHub
bench get-app https://github.com/ERPGulf/myinvois.git

# Install the app on your site
bench --site yoursite.com install-app myinvois_erpgulf

# Apply necessary migrations
bench --site yoursite.com migrate

# Restart bench or supervisor

bench restart
# OR

sudo service supervisor restart


**🔹 Verify Installation**

1️⃣ Log in to ERPNext

2️⃣ Navigate to Help → About

3️⃣ Confirm the LHDN app is listed

**🧾 SST: Service Tax listing and SST-02 return**

For companies with an SST registration number (Company → SST Number):

- **SST Tax Code** (Malaysia Compliance → SST): the Customs service tax codes are created on install/migrate
  (SV default, SVE, SVGR, SVOE, SVZ, SUV, SVBD, OS; purchase PSV, PSVE, IMSV, IMSVE, DTR). Each code has a
  basis (Payment / Accrual) and the SST-02 box it goes to. **OS** (out of scope, e.g. disbursements) is never reported.
- Every Sales / Purchase Invoice line gets a code on save: the line's Item Tax Template code always applies,
  else the code entered on the line, else the invoice's code (fetched from the customer's / supplier's
  *Default SST Tax Code*, e.g. SVE for B2B-exempt customers), else the default code.
- **SST Listing** report: lines per code for a period. Payment-basis codes (SV, SVE, …) are reported when
  the customer pays (Payment Entry, Journal Entry or POS), in proportion to the amount received, with the
  receipt reference. Accrual codes are reported by invoice date, credit notes as negatives.
- **SST-02 Return**: pick company and taxable period; Parts B1, B2 (11c 6%, 11d 8%, 13a credit notes,
  13c, 13d), D (18c1 B2B, 18c2 group relief, 18c3 other exemption, 18d non-taxable) are filled from the
  listing and can be adjusted (11e cards, 13b, 13A, penalty). Totals 12/14/16 and the due date are
  calculated. Submit, cancel and amend; prints in the Customs SST-02 layout.



Feature Details 🔓 License MIT (Or another license)

**🛠 Maintenance**

✅ Actively Maintained

🔄 PRs Welcome

✅ Contributions Encouraged

🏆 Open Source ✅

🎥 Watch our step-by-step tutorial on YouTube:https://youtu.be/ExhjZv2zHaY

**🌟 Development & Contributions**

We welcome contributions! To contribute:

1️⃣ Fork this repository

2️⃣ Improve the code, add features, or fix bugs

3️⃣ Submit a Pull Request for review

4️⃣ Report issues via the Issues section

Your contributions make this project better! 🙌

**📩 Support & Customization**

For implementation support or customization, contact: 📧 support@ERPGulf.com

**👥 Social**

Stay connected and join the community! 🚀

With this app, you're ready to be fully LHDN-compliant! 🎯

