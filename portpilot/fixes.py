"""Catalogue of QNX porting fixes keyed by the compiler or linker message they answer.

Each rule turns a build error into a change of compile or link flags. The flag counts in the notes come from a survey of
151 public QNX port recipes (2026-11-03): -D_QNX_SOURCE in 92, -lsocket in 24, -fPIC in 24, -lm in 11, -lregex in 9.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: str
    cflags: tuple = ()
    ldflags: tuple = ()
    why: str = ""


RULES = [
    Rule("posix-extensions", r"implicit declaration of function '(strdup|strndup|strcasecmp|strncasecmp|usleep|"
         r"gettimeofday|fileno|setenv|unsetenv|realpath|mkstemp|posix_memalign|clock_gettime|nanosleep|getline)'",
         cflags=("-D_QNX_SOURCE",), why="request the POSIX and BSD function declarations used by the project"),
    Rule("posix-types", r"unknown type name '(u_int\d+_t|u_char|u_short|u_long|caddr_t)'|'(timespec|timeval)' has no member",
         cflags=("-D_QNX_SOURCE",), why="request the BSD type declarations used by the project"),
    Rule("sockets", r"undefined reference to `_*(socket|bind|connect|listen|accept|getaddrinfo|freeaddrinfo|gai_strerror|"
         r"setsockopt|getsockopt|recvfrom|sendto|inet_\w+|gethostbyname|getnameinfo|socketpair)'",
         ldflags=("-lsocket",), why="link the project's socket references with libsocket"),
    Rule("regex", r"undefined reference to `(regcomp|regexec|regfree|regerror)'", ldflags=("-lregex",),
         why="link the project's regular-expression references with libregex"),
    Rule("libm", r"undefined reference to `(sqrt|pow|exp|log|sin|cos|floor|ceil|fmod|lround|round)\w*'",
         ldflags=("-lm",), why="math functions are in libm"),
    Rule("pic", r"relocation R_\w+ against .* can not be used when making a shared object; recompile with -fPIC",
         cflags=("-fPIC",), why="shared objects need position-independent code"),
    Rule("signed-char", r"narrowing conversion of '-\d+' from 'int' to 'char'", cflags=("-fsigned-char",),
         why="char is unsigned on AArch64; code written for x86 assumes signed char"),
    Rule("doctest-std-headers", r"doctest\.h:\d+:\d+: error: reference to '(ostream|istream|char_traits)' is ambiguous",
         cflags=("-DDOCTEST_CONFIG_USE_STD_HEADERS",),
         why="older doctest forward-declares std stream types, which clashes with libc++ (the QNX C++ library)"),
    Rule("werror", r"error: .* \[-Werror(=[\w-]+)?\]", cflags=("-Wno-error",),
         why="turn off warnings-as-errors for this port build; warnings still appear in the log"),
]


def match(log):
    """Rules whose pattern appears in a build log, in catalogue order, each at most once."""
    return [r for r in RULES if re.search(r.pattern, log)]


def apply(rules, cflags, ldflags):
    """New flag lists with the rules' flags added once."""
    cflags, ldflags = list(cflags), list(ldflags)
    for r in rules:
        cflags += [f for f in r.cflags if f not in cflags]
        ldflags += [f for f in r.ldflags if f not in ldflags]
    return cflags, ldflags


# Header substitutions this catalogue can apply. None leaves the source change for review.
HEADER_SUBST = {
    "sys/errno.h": "errno.h",
    "sys/sysctl.h": None,      # review how the project queries system settings
    "sys/epoll.h": None,       # select an existing portable event backend if the project provides one
}
MISSING_HEADER = re.compile(r"^(?P<file>(?:[A-Za-z]:)?[^:\n]+?):\d+:\d+: fatal error: (?P<hdr>[\w/.+-]+): No such file", re.M)


def header_patches(log):
    """[(file, old_header, new_header)] for missing headers that have a QNX replacement."""
    out = []
    for m in MISSING_HEADER.finditer(log):
        new = HEADER_SUBST.get(m.group("hdr"))
        item = (m.group("file").replace("\\", "/"), m.group("hdr"), new)
        if new and item not in out:
            out.append(item)
    return out


# If the project ships its own queue macros, force-include that header for these diagnostics.
QUEUE_MACROS = re.compile(r"(expected specifier-qualifier-list before|unknown type name) '(LIST_ENTRY|LIST_HEAD|TAILQ_ENTRY|"
                          r"TAILQ_HEAD|SLIST_ENTRY|SLIST_HEAD|STAILQ_ENTRY|STAILQ_HEAD)'|implicit declaration of function "
                          r"'(LIST_\w+|TAILQ_\w+|SLIST_\w+|STAILQ_\w+)'")
# IPv4/IPv6 socket constants and structs used without <netinet/in.h>.
NETINET = re.compile(r"^(?P<file>(?:[A-Za-z]:)?[^:\n]+?):\d+:\d+: error: (?:'(?:IPPROTO_\w+|INADDR_\w+|IP_\w+|IPV6_\w+)' "
                     r"undeclared|invalid use of undefined type 'struct sockaddr_in6?'|storage size of '\w+' isn't known)", re.M)


def needs_queue_compat(log):
    return bool(QUEUE_MACROS.search(log))


def netinet_files(log):
    """Source files that use IPv4/IPv6 socket names without including <netinet/in.h>."""
    out = []
    for m in NETINET.finditer(log):
        f = m.group("file").replace("\\\\", "/")
        if f not in out:
            out.append(f)
    return out


# For these missing link inputs, stage an empty archive under the requested name. Needed symbols still have to
# resolve through the remaining libraries on the link line.
NO_SUCH_LIB = re.compile(r"cannot find -l(pthread|rt|dl|util|anl|resolv)\b")


def stub_libraries(log):
    return sorted(set(NO_SUCH_LIB.findall(log)))


# Supply PortPilot's byte-order compatibility header when the project reports these unresolved helpers.
ENDIAN_FUNCS = re.compile(r"(undefined reference to `|implicit declaration of function ')(htobe|htole|be|le)(16|32|64)(toh)?")
# CMake 4 refuses projects that still declare cmake_minimum_required below 3.5.
OLD_CMAKE_POLICY = re.compile(r"Compatibility with CMake < 3\.5 has been removed from CMake")


# For this link diagnostic on a Windows build, pass the object list directly to ld in a response file.
LONG_LINK = re.compile(r"spawn of \S+-ld(\.exe)? failed: No such file or directory")


def needs_endian_compat(log):
    return bool(ENDIAN_FUNCS.search(log))


def needs_link_response_file(log):
    return bool(LONG_LINK.search(log))


# FindPkgConfig with REQUIRED on a build host that has no pkg-config
NO_PKG_CONFIG = re.compile(r"Could NOT find PkgConfig \(missing: PKG_CONFIG_EXECUTABLE\)")


def needs_pkg_config(log):
    return bool(NO_PKG_CONFIG.search(log))


def needs_policy_minimum(log):
    return bool(OLD_CMAKE_POLICY.search(log))
