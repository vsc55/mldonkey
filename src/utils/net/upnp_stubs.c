/**************************************************************************/
/*  Copyright (c) 2010 zzz <jian@doatest.com>                             */
/*                                                                        */
/*  mlupnp, a ocaml wraps of libminiupnpc & libnatpmp for mldonkey        */
/*                                                                        */
/*  Permission is hereby granted, free of charge, to any person           */
/*  obtaining a copy of this software and associated documentation files  */
/*  (the "Software"), to deal in the Software without restriction,        */
/*  including without limitation the rights to use, copy, modify, merge,  */
/*  publish, distribute, sublicense, and/or sell copies of the Software,  */
/*  and to permit persons to whom the Software is furnished to do so,     */
/*  subject to the following conditions:                                  */
/*                                                                        */
/*  The above copyright notice and this permission notice shall be        */
/*  included in all copies or substantial portions of the Software.       */
/*                                                                        */
/*  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,       */
/*  EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES       */
/*  OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND              */
/*  NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS   */
/*  BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN    */
/*  ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN     */
/*  CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE      */
/*  SOFTWARE.                                                             */
/**************************************************************************/
/* wraps for libminiupnpc libnatpmp*/

#include "../../../config/config.h"
#include "../../utils/lib/os_stubs.h"

#ifdef ENABLE_UPNP_NATPMP

#include <string.h>
#include <ctype.h>
#include <time.h>

#ifdef __MORPHOS__
#include <inttypes.h>
#endif  /* __MORPHOS__ */

#ifdef HAVE_SYS_RESOURCE_H
#include <sys/resource.h>
#endif /* HAVE_SYS_RESOURCE_H */

#include <pthread.h>
#include <signal.h>
#include <sys/time.h>

#ifdef WIN32
 #include <inttypes.h>
 #include <winsock2.h>
 #include <WS2tcpip.h>
 typedef int socklen_t;
#else
 #include <sys/types.h>
 #include <sys/socket.h>
 #include <netinet/in.h>
 #include <arpa/inet.h>
#endif

#ifdef WIN32
 #define ECONNREFUSED            WSAECONNREFUSED
 #define ECONNRESET              WSAECONNRESET
 #define EHOSTUNREACH            WSAEHOSTUNREACH
 #define EINPROGRESS             WSAEINPROGRESS
 #define ENOTCONN                WSAENOTCONN
 #define EWOULDBLOCK             WSAEWOULDBLOCK
 #define EAFNOSUPPORT            WSAEAFNOSUPPORT
 #define ENETUNREACH             WSAENETUNREACH
 #define sockerrno               WSAGetLastError( )
#else
 #include <errno.h>
 #define sockerrno errno
#endif

#include <miniupnpc/miniupnpc.h>
#include <miniupnpc/upnpcommands.h>
#define ENABLE_STRNATPMPERR
#include <natpmp.h>

#undef  DEBUG_PRINTF_UPNP
#ifdef  DEBUG_PRINTF_UPNP
#define dbg_printf printf
#else
static void dbg_printf (const char *str, ... ){}
#endif

/* can hold max 20 port forwarding, is it enough for all mldonkey bt/ed2k/kad/ft clients I think */
#define MAX_MAPS 20
#define MAX_THREAD_WAIT 30
#define COMMAND_WAIT_SECS 8
#define LIFETIME_SECS 3600
/* a router without NAT-PMP, or that refused: ask again after this time */
#define NATPMP_RETRY_SECS (30 * 60)

enum
{
	UPNP_IGD_NONE = 0,
	UPNP_IGD_VALID_CONNECTED = 1,
	UPNP_IGD_VALID_NOT_CONNECTED = 2,
	UPNP_IGD_INVALID = 3
};

typedef enum
{
    ML_UPNP_IDLE = 0,
    ML_UPNP_ERR,
    ML_UPNP_DISCOVER,
    ML_UPNP_MAP,
    ML_UPNP_UNMAP
}
ml_upnp_state;

typedef enum
{
	ML_NATPMP_IDLE = 0,
	ML_NATPMP_ERR,
	ML_NATPMP_DISCOVER,
	ML_NATPMP_RECV_PUB,
	ML_NATPMP_SEND_MAP,
	ML_NATPMP_RECV_MAP,
	ML_NATPMP_SEND_UNMAP,
	ML_NATPMP_RECV_UNMAP
}
ml_natpmp_state;

typedef enum
{
    ML_PORT_ERROR  = 0,
    ML_PORT_UNMAPPED,
    ML_PORT_UNMAPPING,
    ML_PORT_MAPPING,
    ML_PORT_MAPPED
}
ml_port_forwarding;

typedef struct ml_upnpmp_t
{
	int                enabled;
	unsigned short int intPort;
	unsigned short int extPort;
	int                isTcp;	/*tcp=1, udp=0*/
	char               notes[32];
    char               lanaddr[16];
    int                doPortCheck;
    time_t             overTime;	/* nothing to do until it has passed: the first of the next two */
    time_t             upnpTime;
    time_t             natpmpTime;
    ml_port_forwarding natpmpStatus;
    ml_port_forwarding upnpStatus;

    int                upnpDiscovered;
    unsigned int       upnpMapped;
    ml_upnp_state      upnpState;
    struct UPNPUrls    upnpUrls;
    struct IGDdatas    upnpData;

    unsigned int       natpmpMapped;
    int                natpmpDiscovered;
    ml_natpmp_state    natpmpState;
    time_t             renewTime;
    time_t             commandTime;
    natpmp_t           natpmp;
}ml_upnpmp_t;

static ml_upnpmp_t g_maps[MAX_MAPS];
static ml_upnpmp_t g_unmaps[MAX_MAPS];
static int g_inited = 0;
static int g_running = 0;	/* the thread must go on */
static int g_stopped = 1;	/* there is no thread */
static int g_busy = -1;		/* the item of g_maps that the thread is working with */

/* g_mutex protects all the variables above. The thread does not keep it while
   it talks to the router, that can take many seconds: it works with a copy of
   the item. g_cond wakes up the thread when there is something to do, and
   who waits for the thread when it has done something. */
static pthread_mutex_t g_mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cond = PTHREAD_COND_INITIALIZER;


/** @brief init memset 0 g_maps g_unmaps */
static void init_maps()
{
	pthread_mutex_lock(&g_mutex);
	if ( ! g_inited ){
		memset( g_maps, 0, sizeof(g_maps) );
		memset( g_unmaps, 0, sizeof(g_unmaps) );
		g_inited = 1;
	}
	pthread_mutex_unlock(&g_mutex);
}

/** @brief wait for a signal, at most until the given time; g_mutex must be locked */
static void wait_until( time_t limit )
{
	struct timespec ts;
	ts.tv_sec = limit;
	ts.tv_nsec = 0;
	pthread_cond_timedwait(&g_cond, &g_mutex, &ts);
}

static int same_map( const ml_upnpmp_t * a, const ml_upnpmp_t * b )
{
	return a->intPort == b->intPort && a->extPort == b->extPort && a->isTcp == b->isTcp;
}

/** @brief add a ml_upnpmp_t item to g_maps; g_mutex must be locked */
static int maps_add_item( ml_upnpmp_t * map )
{
	int i;
	int free_item = -1;

	if ( ! g_inited ){
		dbg_printf("g_maps not initialize!\n");
		return -1;
	}

	for (i = 0; i < MAX_MAPS; i++){
		if ( ! g_maps[i].enabled ){
			if ( free_item < 0 ) free_item = i;
		} else if ( same_map(&g_maps[i], map) ){
			dbg_printf("intPort %d, extPort %d, isTcp %d existed\n", map->intPort, map->extPort, map->isTcp);
			return 1;
		}
	}
	if ( free_item < 0 ) return 1;

	i = free_item;
	memcpy(&g_maps[i], map, sizeof(ml_upnpmp_t));
	g_maps[i].enabled = 1;
	g_maps[i].upnpState   = ML_UPNP_DISCOVER;
	g_maps[i].natpmpState = ML_NATPMP_DISCOVER;
	g_maps[i].natpmp.s = -1; /* socket */
	g_maps[i].upnpStatus   = ML_PORT_UNMAPPED;
	g_maps[i].natpmpStatus = ML_PORT_UNMAPPED;
	g_maps[i].overTime = 0;
	dbg_printf("intPort %d, extPort %d, isTcp %d added\n", map->intPort, map->extPort, map->isTcp);
	return 0;
}

/** @brief free what the libraries allocated for this item */
static void
release_map( ml_upnpmp_t * map )
{
	if ( map->upnpDiscovered )
		FreeUPNPUrls( &map->upnpUrls );
	if ( map->natpmpDiscovered && map->natpmp.s >= 0 )
		closenatpmp( &map->natpmp );
	memset(map, 0, sizeof(ml_upnpmp_t));
}

/** @brief this port is not needed any more: put it in g_unmaps for the thread
    to remove it from the router, if it is there; g_mutex must be locked */
static void unmap_later( ml_upnpmp_t * map )
{
	int j;

	if ( map->upnpMapped || map->natpmpMapped ){
		for(j = 0; j < MAX_MAPS; j++){
			if ( !g_unmaps[j].extPort ){
				memcpy(&g_unmaps[j], map, sizeof(ml_upnpmp_t));
				g_unmaps[j].enabled = 0;
				g_unmaps[j].overTime = 0;
				g_unmaps[j].upnpTime = 0;
				g_unmaps[j].natpmpTime = 0;
				memset(map, 0, sizeof(ml_upnpmp_t));
				return;
			}
		}
	}
	release_map(map);
}

/** @brief remove g_maps[i]; g_mutex must be locked */
static void maps_remove( int i )
{
	/* the thread calls unmap_later when it finishes with its copy */
	if ( i == g_busy ) memset(&g_maps[i], 0, sizeof(ml_upnpmp_t));
	else unmap_later(&g_maps[i]);
}

/** @brief remove a ml_upnpmp_t item from g_maps, and add to g_unmaps;
    g_mutex must be locked */
static int maps_remove_item( ml_upnpmp_t * map )
{
	int i;

	if ( ! g_inited ){
		dbg_printf("g_maps not initialize!\n");
		return -1;
	}

	for (i = 0; i < MAX_MAPS; i++){
		if ( g_maps[i].enabled && same_map(&g_maps[i], map) ){
			maps_remove(i);
			return 0;
		}
	}
	/* never added: there is nothing to remove from the router */
	return 0;
}

/** @brief dump ml_upnpmp_t struct */
static void
dumpMap(const ml_upnpmp_t * map, int type)
{
	if (type){
		printf("map->enabled = %d\n", map->enabled);
		printf("map->intPort = %d\n", map->intPort);
		printf("map->extPort = %d\n", map->extPort);
		printf("map->isTcp   = %d\n", map->isTcp);
		printf("map->notes   = %s\n", map->notes);
		printf("map->lanaddr = %02x:%02x:%02x::::%02x:%02x:%02x\n", map->lanaddr[0], map->lanaddr[1], map->lanaddr[2], map->lanaddr[13], map->lanaddr[14], map->lanaddr[15]);

		printf("map->upnpDscv    = %d\n", map->upnpDiscovered);
		printf("map->upnpMapped  = %d\n", map->upnpMapped);
		printf("map->upnpState   = %d\n", map->upnpState);

		printf("map->natpmpDscv  = %d\n", map->natpmpDiscovered);
		printf("map->natpmpMapped= %d\n", map->natpmpMapped);
		printf("map->natpmpState = %d\n", map->natpmpState);

		printf("map->overTime    = %d\n", (unsigned int)map->overTime);
		printf("map->natpmpStatus= %d\n", map->natpmpStatus);
		printf("map->upnpStatus  = %d\n", map->upnpStatus);
	}else{
		printf("%1d ", map->enabled);
		printf("%6d ", map->intPort);
		printf("%6d ", map->extPort);
		printf("%1d ", map->isTcp);
		printf("%16s ", map->notes);
		printf("%02x:%02x:%02x::::%02x:%02x:%02x ", map->lanaddr[0], map->lanaddr[1], map->lanaddr[2], map->lanaddr[13], map->lanaddr[14], map->lanaddr[15]);

		printf("%1d ", map->upnpDiscovered);
		printf("%1d ", map->upnpMapped);
		printf("%1d ", map->upnpState);

		printf("%1d ", map->natpmpDiscovered);
		printf("%1d ", map->natpmpMapped);
		printf("%1d ", map->natpmpState);
		printf("%10d ", (unsigned int)map->overTime);
		printf("%1d ", map->natpmpStatus);
		printf("%1d ", map->upnpStatus);
		printf("\n");
	}
}

value
ml_upnpDumpMaps(value unused)
{
	int i;
	ml_upnpmp_t * map;

	pthread_mutex_lock(&g_mutex);
	printf("=============== g_unmaps ===============\n");
	printf("enabled intPort extPort isTcp notes lanaddr upnpDscv upnpMapped upnpState natpmpDscv natpmpMapped natpmpState overTime natpmpStatus upnpStatus\n");
	for(i = 0; i < MAX_MAPS; i++ ){
		map = &g_unmaps[i];
		dumpMap( map, 0 );
	}
	printf("=============== g_maps ===============\n");
	printf("enabled intPort extPort isTcp notes lanaddr upnpDscv upnpMapped upnpState natpmpDscv natpmpMapped natpmpState overTime natpmpStatus upnpStatus\n");
	for(i = 0; i < MAX_MAPS; i++ ){
		map = &g_maps[i];
		dumpMap( map, 0 );
	}
	pthread_mutex_unlock(&g_mutex);

	return Val_unit;
}


static inline int
getStatus( const ml_upnpmp_t * map )
{
	if (map->natpmpStatus > map->upnpStatus)
		return map->natpmpStatus;
	else
		return map->upnpStatus;
}

static const char*
getNatStateStr( const int state )
{
    switch( state )
    {
        case ML_PORT_MAPPING:   return "Starting";
        case ML_PORT_MAPPED:    return "Forwarded";
        case ML_PORT_UNMAPPING: return "Stopping";
        case ML_PORT_UNMAPPED:  return "Not forwarded";
        default:                return "???";
    }
}

const char*
str_errno( const int i )
{
    const char * ret = strerror( i );

    if( ret == NULL )
        ret = "Unknown Error";
    return ret;
}

static int
canSendCommand( ml_upnpmp_t * map )
{
    return time(NULL) >= map->commandTime;
}

static void
setCommandTime( ml_upnpmp_t * map )
{
    map->commandTime = time(NULL) + COMMAND_WAIT_SECS;
}

/** @brief ask the router to forward the port, or with 0 seconds to stop */
static int
natpmpSend( ml_upnpmp_t * map, int lifetime )
{
    const int val =
        sendnewportmappingrequest( &map->natpmp,
                                   map->isTcp ? NATPMP_PROTOCOL_TCP : NATPMP_PROTOCOL_UDP,
                                   map->intPort,
                                   lifetime ? map->extPort : 0,
                                   lifetime );
    dbg_printf( "sendnewportmappingrequest = %d\n", val );
    setCommandTime( map );
    return val;
}

/** @brief is it the answer to the last request of this item? */
static int
natpmpAnswers( const ml_upnpmp_t * map, const natpmpresp_t * resp )
{
    return resp->type == ( map->isTcp ? NATPMP_RESPTYPE_TCPPORTMAPPING : NATPMP_RESPTYPE_UDPPORTMAPPING )
        && resp->pnu.newportmapping.privateport == map->intPort;
}

static int
natpmpPulse( ml_upnpmp_t * map )
{
    int ret;

    if( map->enabled && ( map->natpmpState == ML_NATPMP_ERR ) )
    {
        /* some time after an error: from the start, the router can be another one */
        if( map->natpmpDiscovered && map->natpmp.s >= 0 )
            closenatpmp( &map->natpmp );
        map->natpmp.s = -1;
        map->natpmpDiscovered = 0;
        map->natpmpMapped = 0;
        map->natpmpState = ML_NATPMP_DISCOVER;
    }

    if( map->enabled && ( map->natpmpState == ML_NATPMP_DISCOVER ) )
    {
        int val = initnatpmp( &map->natpmp, 0, 0 );
        dbg_printf( "initnatpmp = %d\n", val );
        if( val >= 0 )
        {
            val = sendpublicaddressrequest( &map->natpmp );
            dbg_printf( "sendpublicaddressrequest = %d\n", val );
        }
        map->natpmpState = val < 0 ? ML_NATPMP_ERR : ML_NATPMP_RECV_PUB;
        map->natpmpDiscovered = 1;
    }

    if( map->natpmpState == ML_NATPMP_RECV_PUB )
    {
        natpmpresp_t response;
        const int    val = readnatpmpresponseorretry( &map->natpmp,
                                                      &response );
        dbg_printf( "readnatpmpresponseorretry = %d\n", val );
        if( val >= 0 )
        {
            dbg_printf( "Found public address \"%s\"\n", inet_ntoa( response.pnu.publicaddress.addr ) );
            map->natpmpState = ML_NATPMP_IDLE;
        }
        else if( val != NATPMP_TRYAGAIN )
        {
        	 map->natpmpState = ML_NATPMP_ERR;
        }
    }

    if( (  map->natpmpState == ML_NATPMP_IDLE ) || (  map->natpmpState == ML_NATPMP_ERR ) )
    {
        if(  map->natpmpMapped && ( ! map->enabled ) )
            map->natpmpState = ML_NATPMP_SEND_UNMAP;
    }

    if( ( map->natpmpState == ML_NATPMP_SEND_UNMAP ) && canSendCommand( map ) )
        map->natpmpState = natpmpSend( map, 0 ) < 0 ? ML_NATPMP_ERR : ML_NATPMP_RECV_UNMAP;

    if( map->natpmpState == ML_NATPMP_RECV_UNMAP )
    {
        natpmpresp_t resp;
        const int    val = readnatpmpresponseorretry( &map->natpmp, &resp );
        dbg_printf( "readnatpmpresponseorretry = %d\n", val );
        if( val >= 0 && ! natpmpAnswers( map, &resp ) )
            map->natpmpState = ML_NATPMP_SEND_UNMAP;
        else if( val >= 0 )
        {
            dbg_printf( "no longer forwarding port %d\n", map->intPort );
            map->natpmpMapped = 0;
            map->commandTime = 0;
            /* still wanted: the router gave another port, see below */
            map->natpmpState = map->enabled ? ML_NATPMP_ERR : ML_NATPMP_IDLE;
        }
        else if( val != NATPMP_TRYAGAIN )
        {
        	map->natpmpState = ML_NATPMP_ERR;
        }
    }

    if( map->natpmpState == ML_NATPMP_IDLE )
    {
        if( map->enabled && !map->natpmpMapped && map->natpmpDiscovered )
        	map->natpmpState = ML_NATPMP_SEND_MAP;

        else if( map->enabled && map->natpmpMapped && time(NULL) >= map->renewTime )
            map->natpmpState = ML_NATPMP_SEND_MAP;
    }

    if( ( map->natpmpState == ML_NATPMP_SEND_MAP ) && canSendCommand( map ) )
        map->natpmpState = natpmpSend( map, LIFETIME_SECS ) < 0 ? ML_NATPMP_ERR : ML_NATPMP_RECV_MAP;

    if( map->natpmpState == ML_NATPMP_RECV_MAP )
    {
        natpmpresp_t resp;
        const int    val = readnatpmpresponseorretry( &map->natpmp, &resp );
        dbg_printf( "readnatpmpresponseorretry = %d\n", val );
        if( val >= 0 && ! natpmpAnswers( map, &resp ) )
            map->natpmpState = ML_NATPMP_SEND_MAP;
        else if( val >= 0 )
        {
            /* the router can give less time than asked for: renew at half of it */
            const uint32_t lifetime = resp.pnu.newportmapping.lifetime;
            map->renewTime = time(NULL)
                + ( lifetime < 2 ? 1 : lifetime > LIFETIME_SECS ? LIFETIME_SECS / 2 : lifetime / 2 );
            map->natpmpMapped = 1;
            map->commandTime = 0;
            map->natpmpState = ML_NATPMP_IDLE;
            /* the peers only know the port of the options: another one is useless */
            if( resp.pnu.newportmapping.mappedpublicport != map->extPort )
                map->natpmpState = ML_NATPMP_SEND_UNMAP;
            dbg_printf( "Port %d forwarded for %u seconds\n",
                        resp.pnu.newportmapping.mappedpublicport, (unsigned) lifetime );
        }
        else if( val != NATPMP_TRYAGAIN )
        {
            map->natpmpState = ML_NATPMP_ERR;
        }
    }

    switch( map->natpmpState )
    {
        case ML_NATPMP_IDLE:
            ret = map->natpmpMapped ? ML_PORT_MAPPED : ML_PORT_UNMAPPED; break;

        case ML_NATPMP_DISCOVER:
            ret = ML_PORT_UNMAPPED; break;

        case ML_NATPMP_RECV_PUB:
            ret = ML_PORT_MAPPING; break;

        case ML_NATPMP_SEND_MAP:
        case ML_NATPMP_RECV_MAP:
            /* while it is renewed the port continues forwarded */
            ret = map->natpmpMapped ? ML_PORT_MAPPED : ML_PORT_MAPPING; break;

        case ML_NATPMP_SEND_UNMAP:
        case ML_NATPMP_RECV_UNMAP:
            ret = ML_PORT_UNMAPPING; break;

        default:
            ret = ML_PORT_ERROR; break;
    }
    return ret;
}

/** @brief the item has nothing to do with NAT-PMP until this time has passed */
static time_t
natpmpWait( const ml_upnpmp_t * map, time_t now )
{
    if( map->natpmpState == ML_NATPMP_ERR ) return now + NATPMP_RETRY_SECS;
    if( map->natpmpState == ML_NATPMP_IDLE && map->natpmpMapped && map->enabled )
        return map->renewTime - 1;
    /* waiting for an answer */
    return now;
}


static int
upnpPulse( ml_upnpmp_t * map )
{
    int ret;

    if( map->enabled && ( map->upnpState == ML_UPNP_DISCOVER ) )
    {
        struct UPNPDev * devlist;
        errno = 0;
        devlist = upnpDiscover(
          2000, /* delay */
          NULL, /* multicastif */
          NULL, /* minissdpsock */
          0,    /* localport */
          0,    /* ipv6 */
#if MINIUPNPC_API_VERSION >= 14
          2,    /* ttl */
#endif
          NULL  /* error */
        );
        if( devlist == NULL )
        {
            dbg_printf( "upnpDiscover failed (errno %d - %s)\n", errno,  str_errno( errno ) );
        }
        errno = 0;
#if MINIUPNPC_API_VERSION <= 17
        if( UPNP_IGD_VALID_CONNECTED == UPNP_GetValidIGD( devlist, &map->upnpUrls, &map->upnpData,
        		map->lanaddr, sizeof( map->lanaddr ) ) )
#else
        if( UPNP_IGD_VALID_CONNECTED == UPNP_GetValidIGD( devlist, &map->upnpUrls, &map->upnpData,
        		map->lanaddr, sizeof( map->lanaddr ), NULL, 0 ) )
#endif
        {
            dbg_printf( "Found Internet Gateway Device \"%s\" \n", map->upnpUrls.controlURL );
            dbg_printf( "Local Address is \"%s\" \n", map->lanaddr );
            map->upnpState = ML_UPNP_IDLE;
            map->upnpDiscovered = 1;
        }
        else
        {
            map->upnpState = ML_UPNP_ERR;
            dbg_printf( "UPNP_GetValidIGD failed (errno %d - %s)\n", errno, str_errno( errno ) );
            dbg_printf( "If your router supports UPnP, please make sure UPnP is enabled!\n" );
        }
        freeUPNPDevlist( devlist );
    }

    if( map->upnpState == ML_UPNP_IDLE )
    {
        if( map->upnpMapped && ( !map->enabled ) )
        	map->upnpState = ML_UPNP_UNMAP;
    }

    if( map->enabled && map->upnpMapped && map->doPortCheck )
    {
        char portStr[8];
        char intPort[8];
        char intClient[16];
        char type[8];
        int i;

        snprintf( portStr, sizeof( portStr ), "%d", map->extPort );
        snprintf( type, sizeof( type ), "%s", ( map->isTcp ? "TCP" : "UDP" ) );
        i = UPNP_GetSpecificPortMappingEntry( map->upnpUrls.controlURL,
                                              map->upnpData.first.servicetype, portStr,
                                              type,
#if MINIUPNPC_API_VERSION >= 10
                                              NULL, /* remoteHost */
#endif
                                              intClient, intPort, NULL, NULL, NULL );
        if( i != UPNPCOMMAND_SUCCESS )
        {
            dbg_printf( "Port %d isn't forwarded\n", map->extPort );
            map->upnpMapped = 0;
        }
        map->doPortCheck = 0;
    }

    if( map->upnpState == ML_UPNP_UNMAP )
    {
        char portStr[16];
        char type[8];
        snprintf( portStr, sizeof( portStr ), "%d", map->extPort );
        snprintf( type, sizeof( type ), "%s", ( map->isTcp ? "TCP" : "UDP" ) );
        UPNP_DeletePortMapping( map->upnpUrls.controlURL,
                                map->upnpData.first.servicetype,
                                portStr, type, NULL );
        dbg_printf( "Stopping port forwarding through \"%s\", service \"%s\"\n", map->upnpUrls.controlURL, map->upnpData.first.servicetype );
        map->upnpMapped = 0;
        map->upnpState = ML_UPNP_IDLE;
    }

    if( map->upnpState == ML_UPNP_IDLE )
    {
        if( map->enabled && !map->upnpMapped )
            map->upnpState = ML_UPNP_MAP;
    }

    if( map->upnpState == ML_UPNP_MAP )
    {
        int  err = -1;
        errno = 0;

        if( !map->upnpUrls.controlURL || !map->upnpData.first.servicetype )
            map->upnpMapped = 0;
        else
        {
            char intPortStr[16];
            char extPortStr[16];
            char desc[64];
            char type[8];
            snprintf( intPortStr, sizeof( intPortStr ), "%d", map->intPort );
            snprintf( extPortStr, sizeof( extPortStr ), "%d", map->extPort );
            snprintf( desc, sizeof( desc ), "%s", map->notes );
            snprintf( type, sizeof( type ), "%s", ( map->isTcp ? "TCP" : "UDP" ) );
            err = UPNP_AddPortMapping( map->upnpUrls.controlURL,
                                       map->upnpData.first.servicetype,
                                       extPortStr, intPortStr, map->lanaddr,
                                       desc, type, NULL, "0" );
            map->upnpMapped = !err;
        }
        dbg_printf( "Port forwarding through \"%s\", service \"%s\". (local address[%s:%d])\n", map->upnpUrls.controlURL, map->upnpData.first.servicetype, map->lanaddr, map->intPort );
        if( map->upnpMapped )
        {
            dbg_printf( "Port forwarding successful!\n" );
            //handle->port = port;
            map->upnpState = ML_UPNP_IDLE;
        }
        else
        {
            dbg_printf( "Port forwarding failed with error %d (errno %d - %s)\n", err, errno, str_errno( errno ) );
            dbg_printf( "If your router supports UPnP, please make sure UPnP is enabled!\n" );
            //handle->port = -1;
            map->upnpState = ML_UPNP_ERR;
        }
    }

    switch( map->upnpState )
    {
        case ML_UPNP_DISCOVER:
            ret = ML_PORT_UNMAPPED; break;

        case ML_UPNP_MAP:
            ret = ML_PORT_MAPPING; break;

        case ML_UPNP_UNMAP:
            ret = ML_PORT_UNMAPPING; break;

        case ML_UPNP_IDLE:
            ret = map->upnpMapped ? ML_PORT_MAPPED
                  : ML_PORT_UNMAPPED; break;

        default:
            ret = ML_PORT_ERROR; break;
    }

    return ret;
}


/** @brief is there something to do now for this item of the given table? */
static int
must_pulse( const ml_upnpmp_t * table, int i, time_t now )
{
	if ( ! table[i].extPort || table[i].overTime >= now ) return 0;
	return table == g_maps ? table[i].enabled : ! table[i].enabled;
}

/** @brief one step for table[i]; g_mutex must be locked, and it is unlocked
    while talking to the router */
static void
pulse_item( ml_upnpmp_t * table, int i, time_t now )
{
	ml_upnpmp_t map, before;
	int oldStatus;

	before = table[i];
	map = before;
	if ( table == g_maps ) g_busy = i;
	pthread_mutex_unlock(&g_mutex);

	oldStatus = getStatus( &map );
	if ( map.natpmpTime < now ){
		map.natpmpStatus = natpmpPulse( &map );
		map.natpmpTime = natpmpWait( &map, now );
	}
	if ( map.upnpTime < now ){
		switch (map.upnpStatus){
		case ML_PORT_MAPPED:
			map.upnpTime = now + 60 * 20;
			break;
		case ML_PORT_ERROR:
			map.upnpTime = now + 60;
			break;
		default:
			/* in progress.  pulse frequently. */
			map.upnpTime = now + 333;
			break;
		}
		map.doPortCheck = table == g_maps;
		map.upnpStatus = upnpPulse( &map );
	}
	map.overTime = map.natpmpTime < map.upnpTime ? map.natpmpTime : map.upnpTime;
#ifdef DEBUG_PRINTF_UPNP
	dumpMap(&map, 1);
	dbg_printf( "port forwarding state \"%s\" -> \"%s\"\n", getNatStateStr( oldStatus ), getNatStateStr( getStatus( &map ) ) );
#endif

	pthread_mutex_lock(&g_mutex);
	g_busy = -1;
	if ( table == g_unmaps ){
		/* nobody else changes the items of g_unmaps that are in use */
		if ( ! map.upnpMapped && ( ! map.natpmpMapped || map.natpmpState == ML_NATPMP_ERR ) )
			release_map( &map );
		table[i] = map;
	} else if ( table[i].enabled && same_map(&table[i], &before) ){
		table[i] = map;
	} else {
		/* removed in the meantime */
		unmap_later( &map );
	}
	pthread_cond_broadcast(&g_cond);
}

static void *
upnpNatpmpThread(void * arg)
{
	int i;
	time_t now;
#if !defined(PTW32_STATIC_LIB) && !defined(WIN32)
	sigset_t mask;

	/* Block all signals so that we don't try to execute a Caml signal handler */
	sigfillset(&mask);
	pthread_sigmask(SIG_BLOCK, &mask, NULL);
#endif

	pthread_mutex_lock(&g_mutex);
	while( g_running ){
		time_t next;

		now = time(NULL);
		for(i = 0; i < MAX_MAPS && g_running; i++)
			if ( must_pulse(g_unmaps, i, now) ) pulse_item( g_unmaps, i, now );
		now = time(NULL);
		for(i = 0; i < MAX_MAPS && g_running; i++)
			if ( must_pulse(g_maps, i, now) ) pulse_item( g_maps, i, now );

		/* something could be added while the mutex was unlocked */
		now = time(NULL);
		next = now + 30;
		for(i = 0; i < MAX_MAPS; i++){
			if ( g_unmaps[i].extPort && g_unmaps[i].overTime < next ) next = g_unmaps[i].overTime + 1;
			if ( g_maps[i].enabled && g_maps[i].extPort && g_maps[i].overTime < next ) next = g_maps[i].overTime + 1;
		}
		if ( g_running && next > now ) wait_until( next );
	}
	g_stopped = 1;
	pthread_cond_broadcast(&g_cond);
	pthread_mutex_unlock(&g_mutex);
	dbg_printf("upnp thread stopped!\n");

	return NULL;
}

static void
upnp_thread_start( )
{
	init_maps();

	pthread_mutex_lock(&g_mutex);
	if ( ! g_running ){
		g_running = 1;
		/* a thread that was told to stop and is still busy goes on */
		if ( g_stopped ){
			int err;
			pthread_t thread;
			pthread_attr_t attr;
			pthread_attr_init(&attr);
			pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
			g_stopped = 0;
			err = pthread_create(&thread, &attr, upnpNatpmpThread, NULL);
			pthread_attr_destroy(&attr);
			if(err){
				fprintf(stderr, "Error while starting upnp thread: %s\n", strerror(err));
				g_running = 0;
				g_stopped = 1;
			}
		}
	}else{
		dbg_printf("threading had started\n");
	}
	pthread_mutex_unlock(&g_mutex);
}

/** @brief tell the thread to stop, and wait for it some seconds. If it is
    still busy with the router, it ends by itself */
static void
upnp_thread_stop( int wait )
{
	time_t limit = time(NULL) + wait;

	pthread_mutex_lock(&g_mutex);
	g_running = 0;
	pthread_cond_broadcast(&g_cond);
	while ( ! g_stopped && time(NULL) < limit ) wait_until( limit );
	pthread_mutex_unlock(&g_mutex);
}

/** @brief ocaml api, init memset g_maps g_unmaps to 0 */
value
ml_upnpInitMaps(value unused)
{
	init_maps();
	return Val_unit;
}


/** @brief ocaml api, start the upnp thread */
value
ml_upnp_job_start( value unused )
{
	upnp_thread_start( );
	return Val_unit;
}


/** @brief ocaml api, stop the upnp thread */
value
ml_upnp_job_stop( value wait_v )
{
	int wait = Int_val( wait_v );
	if (wait < 1) wait = MAX_THREAD_WAIT;

	enter_blocking_section();
	upnp_thread_stop( wait );
	leave_blocking_section();
	return Val_unit;
}

/** @brief caml api, new ml_upnpmp_t struct from int_port, ext_port, type, notes, and add to g_maps */
value
ml_upnpAddMap(value m_enabled, value m_intPort, value m_extPort, value m_type, value m_notes)
{
	ml_upnpmp_t map;
	char *s = NULL;

	memset(&map, 0, sizeof(ml_upnpmp_t));

	map.enabled = Int_val(m_enabled);
	map.intPort = Int_val(m_intPort);
	map.extPort = Int_val(m_extPort);
	map.isTcp   = Int_val(m_type);
	s = String_val(m_notes);
	if (s && *s){
		strncpy(map.notes, s, 32-1);
	}else{
		strncpy(map.notes, "mldonkey", 32-1);
	}

	pthread_mutex_lock(&g_mutex);
	maps_add_item( &map );
	pthread_cond_broadcast(&g_cond);
	pthread_mutex_unlock(&g_mutex);

	return Val_unit;
}

/** @brief caml api, new ml_upnpmp_t struct from int_port, ext_port, type, notes, and remove from g_maps, add to g_unmaps */
value
ml_upnpRemoveMap(value m_enabled, value m_intPort, value m_extPort, value m_type, value m_notes)
{
	ml_upnpmp_t map;
	char *s = NULL;

	memset(&map, 0, sizeof(ml_upnpmp_t));

	map.enabled = Int_val(m_enabled);
	map.intPort = Int_val(m_intPort);
	map.extPort = Int_val(m_extPort);
	map.isTcp   = Int_val(m_type);
	s =  String_val(m_notes);
	if (s && *s){
		strncpy(map.notes, s, 32-1);
	}else{
		strncpy(map.notes, "mldonkey", 32-1);
	}
	pthread_mutex_lock(&g_mutex);
	maps_remove_item( &map );
	pthread_cond_broadcast(&g_cond);
	pthread_mutex_unlock(&g_mutex);

	return Val_unit;
}

/** @brief are there items to remove from the router? g_mutex must be locked */
static int
pending_unmaps( void )
{
	int i;
	if ( g_busy >= 0 ) return 1;
	for (i = 0; i < MAX_MAPS; i++)
		if ( g_unmaps[i].extPort ) return 1;
	return 0;
}

/** @brief caml api, stop all maps in g_maps, call before mldonkey exit to clear router */
value
ml_upnpRemoveAllMaps(value wait_v)
{
	int i;
	int wait = Int_val( wait_v );
	time_t limit;

	if (wait < 1) wait = MAX_THREAD_WAIT;

	enter_blocking_section();
	limit = time(NULL) + wait;
	pthread_mutex_lock(&g_mutex);
	for (i = 0; i < MAX_MAPS; i++)
		if ( g_maps[i].enabled ) maps_remove(i);
	pthread_cond_broadcast(&g_cond);
	/* without a thread nobody would remove them */
	while ( g_running && pending_unmaps() && time(NULL) < limit ) wait_until( limit );
	pthread_mutex_unlock(&g_mutex);
	leave_blocking_section();
	return Val_unit;
}

/** @brief caml api, reutrn all maps in g_maps to a list[tuple(7 items)] */
value
ml_upnpGetMaps(value unused)
{
	CAMLparam0 ();
	int i;

	CAMLlocal3( maps, map, cons );
	ml_upnpmp_t copy[MAX_MAPS];
	maps = Val_emptylist;

	/* the allocations can run OCaml code: not with the mutex locked */
	pthread_mutex_lock(&g_mutex);
	memcpy( copy, g_maps, sizeof(copy) );
	pthread_mutex_unlock(&g_mutex);

	for (i = MAX_MAPS - 1; i >= 0; i--){
		if ( ! copy[i].enabled ){
			continue;
		}

		map = caml_alloc_tuple( 7 );
		Store_field( map, 0, Val_int(copy[i].enabled) );
		Store_field( map, 1, Val_int(copy[i].intPort) );
		Store_field( map, 2, Val_int(copy[i].extPort) );
		Store_field( map, 3, Val_int(copy[i].isTcp) );
		Store_field( map, 4, Val_int(copy[i].natpmpStatus) );
		Store_field( map, 5, Val_int(copy[i].upnpStatus) );
		Store_field( map, 6, caml_copy_string(copy[i].notes) );

		cons = caml_alloc( 2, 0 );
		Store_field( cons, 0, map ); // head
		Store_field( cons, 1, maps ); // tail
		maps = cons;
	}
	CAMLreturn( maps );
}


#else /* for ifdef ENABLE_UPNP_NATPMP */
/* no include upnp natpmp, dummy api here */
value
ml_upnpInitMaps(value unused)
{
	return Val_unit;
}

/** @brief ocaml api, start the upnp thread */
value
ml_upnp_job_start( value unused )
{
	return Val_unit;
}

/** @brief ocaml api, stop the upnp thread */
value
ml_upnp_job_stop( value wait_v )
{
	return Val_unit;
}

value
ml_upnpDumpMaps(value unused)
{
	return Val_unit;
}

value
ml_upnpAddMap(value m_enabled, value m_intPort, value m_extPort, value m_type, value m_notes)
{
	return Val_unit;
}

value
ml_upnpRemoveMap(value m_enabled, value m_intPort, value m_extPort, value m_type, value m_notes)
{
	return Val_unit;
}

value
ml_upnpRemoveAllMaps(value wait_v)
{
	return Val_unit;
}

value
ml_upnpGetMaps(value unused)
{
	return Val_emptylist;
}

#endif
