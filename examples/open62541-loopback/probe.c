#include <open62541/client_config_default.h>
#include <open62541/client_highlevel.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static UA_Client *connect_tutorial(void) {
    for (int i = 0; i < 8; ++i) {
        UA_Client *client = UA_Client_new();
        if (!client)
            return NULL;
        UA_ClientConfig_setDefault(UA_Client_getConfig(client));
        UA_Client_getConfig(client)->timeout = 2000;
        if (UA_Client_connect(client, "opc.tcp://127.0.0.1:4840") == UA_STATUSCODE_GOOD)
            return client;
        UA_Client_delete(client);
        sleep(1);
    }
    return NULL;
}

static int read_expected(UA_Client *client, UA_NodeId node, UA_Int32 expected) {
    UA_Variant value;
    UA_Variant_init(&value);
    UA_StatusCode status = UA_Client_readValueAttribute(client, node, &value);
    int match = 0;
    if (status == UA_STATUSCODE_GOOD &&
        UA_Variant_hasScalarType(&value, &UA_TYPES[UA_TYPES_INT32])) {
        UA_Int32 observed = *(UA_Int32 *)value.data;
        printf("OPCUA READ Int32 %d\n", (int)observed);
        match = (observed == expected);
    } else {
        printf("OPCUA READ failed: %s or unexpected type\n", UA_StatusCode_name(status));
    }
    UA_Variant_clear(&value);
    return match;
}

static int write_value(UA_Client *client, UA_NodeId node, UA_Int32 next) {
    UA_Variant value;
    UA_Variant_init(&value);
    UA_StatusCode status = UA_Variant_setScalarCopy(&value, &next, &UA_TYPES[UA_TYPES_INT32]);
    if (status == UA_STATUSCODE_GOOD)
        status = UA_Client_writeValueAttribute(client, node, &value);
    UA_Variant_clear(&value);
    printf("OPCUA WRITE Int32 %d %s\n", (int)next, UA_StatusCode_name(status));
    return status == UA_STATUSCODE_GOOD;
}

int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "write") && strcmp(argv[1], "restore")))
        return 2;
    int restore = (strcmp(argv[1], "restore") == 0);
    UA_Client *client = connect_tutorial();
    if (!client) {
        puts("OPCUA loopback connection failed");
        return 3;
    }
    /* The simulated variable is defined in the upstream tutorial server. */
    UA_NodeId node = UA_NODEID_STRING(1, "the.answer");
    UA_Int32 before = restore ? 71 : 43;
    UA_Int32 after = restore ? 43 : 71;
    int passed = read_expected(client, node, before) && write_value(client, node, after)
                 && read_expected(client, node, after);
    UA_Client_disconnect(client);
    UA_Client_delete(client);
    return passed ? 0 : 1;
}
