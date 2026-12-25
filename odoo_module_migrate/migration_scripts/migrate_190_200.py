# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import csv
import io
import os
import re

from odoo_module_migrate.base_migration_script import BaseMigrationScript

_OLD_ACCESS_FILE = "ir.model.access.csv"
_NEW_ACCESS_FILE = "ir.access.csv"
_NEW_ACCESS_HEADER = [
    "id",
    "name",
    "model_id/id",
    "group_id/id",
    "operation",
    "domain",
]
# Odoo 20 spells the operations in this fixed order.
_PERM_COLUMNS = [
    ("c", "perm_create"),
    ("r", "perm_read"),
    ("u", "perm_write"),
    ("d", "perm_unlink"),
]


def migrate_ir_model_access_to_ir_access(
    logger, module_path, module_name, manifest_path, migration_steps, tools
):
    """Convert security/ir.model.access.csv to the ir.access.csv of Odoo 20.

    This follows odoo/upgrade_code/19.4-00-ir-access.py, which also folds the
    ir.rule records into the domain column but needs the sources of all the
    dependencies. This conversion only covers the CSV; ir.rule records are
    reported by text_errors.
    """
    for old_file in tools.get_files(module_path, (".csv",)):
        if old_file.name != _OLD_ACCESS_FILE:
            continue
        reader = csv.DictReader(io.StringIO(tools._read_content(old_file)))
        # ir.access has an active field too: keep inactive accesses inactive
        has_active = "active" in (reader.fieldnames or [])
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(_NEW_ACCESS_HEADER + (["active"] if has_active else []))
        for row in reader:
            xmlid = row.get("id") or ""
            model_xmlid = row.get("model_id:id") or row.get("model_id/id") or ""
            group_xmlid = row.get("group_id:id") or row.get("group_id/id") or ""
            operation = "".join(
                letter
                for letter, column in _PERM_COLUMNS
                if (row.get(column) or "0").strip() not in ("0", "", "False")
            )
            if not operation:
                logger.warning(
                    "[20] access '%s' grants no operation, it has been removed."
                    " File %s" % (xmlid, old_file)
                )
                continue
            if "." in xmlid and xmlid.split(".")[0] != module_name:
                logger.warning(
                    "[20] access '%s' modifies an access of another module: check"
                    " that it still exists in Odoo 20. File %s" % (xmlid, old_file)
                )
            if not group_xmlid:
                # An ir.access without group is a restriction, not a permission
                logger.warning(
                    "[20] access '%s' has no group, base.group_everyone has been"
                    " set. File %s" % (xmlid, old_file)
                )
                group_xmlid = "base.group_everyone"
            values = [
                xmlid,
                row.get("name") or model_xmlid,
                model_xmlid,
                group_xmlid,
                operation,
                "",
            ]
            writer.writerow(values + ([row["active"]] if has_active else []))
        new_file = old_file.with_name(_NEW_ACCESS_FILE)
        tools._write_content(new_file, output.getvalue())
        os.remove(old_file)
        logger.info("Converted %s to %s" % (old_file, new_file))

    tools._replace_in_file(
        manifest_path,
        {re.escape(_OLD_ACCESS_FILE): _NEW_ACCESS_FILE},
        "Replace %s by %s in manifest" % (_OLD_ACCESS_FILE, _NEW_ACCESS_FILE),
    )


class MigrationScript(BaseMigrationScript):
    _GLOBAL_FUNCTIONS = [migrate_ir_model_access_to_ir_access]
