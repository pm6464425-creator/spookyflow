"""Fix the rooted/virtual cwd mismatch; every command uses one resolver.
The resolver contract is now explicitly FTP-visible cwd, not physical cwd.
Fail closed on oversized paths; never silently discard a component."""
from pathlib import Path
p=Path("engine/src/resolve.c")
s=p.read_text()
start=s.index('    /* base may already contain the root prefix')
end=s.index('    /* resolve arg components against the stack */',start)
s=s[:start]+s[end:]
s=s.replace('if (n < stackcap)\n            stack[n++] = start;', 'if (n == stackcap) return stackcap + 1;\n        stack[n++] = start;')
s=s.replace('    if (!root || !cwd || !arg || !out)',"    if (!root || !cwd || !arg || !out || root[0]!='/' || cwd[0]!='/' || strlen(arg)>=OPFTP_MAX_PATH)")
s=s.replace('    /* resolve arg components against the stack */','    if (n > 512) return -1;\n    /* resolve arg components against the stack */')
s=s.replace('    for (unsigned i = 0; i < an; i++) {','    if (an > 512) return -1;\n    for (unsigned i = 0; i < an; i++) {')
s=s.replace('            if (n < 512)\n                stack[n++] = c;', '            if (n == 512) return -1;\n            stack[n++] = c;')
assert 'base may already contain' not in s and 'if (n == 512)' in s and 'if (an > 512)' in s
p.write_text(s)
p=Path("engine/src/opftp.h")
s=p.read_text().replace('Resolve \x60arg\x60 against \x60cwd\x60 into canonical absolute \x60out\x60.', 'Resolve arg against FTP-visible cwd into physical absolute out.')
p.write_text(s)
p=Path("engine/src/commands.c")
s=p.read_text()
s=s.replace('#include "opftp.h"','#include "opftp.h"\n#include "jhp_diag.h"',1)
old='    return opftp_path_resolve(s->root, c->cwd, arg, out, outsz, trailing);'
assert s.count(old)==1
s=s.replace(old,'''    int rc=opftp_path_resolve(s->root,c->cwd,arg,out,outsz,trailing);
    if(rc==0)jhp_diag("PATH_RESOLVE cwd=%.180s arg=%.180s physical=%.400s",c->cwd,arg,out);
    else jhp_diag("PATH_REJECT cwd=%.180s arg=%.180s rc=%d",c->cwd,arg,rc);
    return rc;''')
p.write_text(s)
p=Path("engine/tests/test_units.c")
s=p.read_text()
assert s.count('"/srv", "/srv/a"')==3
s=s.replace('"/srv", "/srv/a"','"/srv", "/a"')
p.write_text(s)
print("PASS root-relative cwd correction and path logging")
