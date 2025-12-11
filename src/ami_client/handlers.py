"""
AMI Event Handlers for Optimax
"""
import logging
from typing import Dict, Any
from django.utils import timezone
from django.core.cache import cache

from shared.utils import PerformanceTimer, handle_exceptions
from shared.constants import CACHE_KEYS

from .models import AMIChannel, AMIPeer, AMIAction
from queue_processor.models import Agent, CallSession
from queue_processor.services import AgentService

logger = logging.getLogger(__name__)


class AMIEventHandler:
    """
    Centralized AMI event handler
    """
    
    @staticmethod
    @handle_exceptions
    async def handle_event(event_data: Dict[str, Any]):
        """
        Main event handler - routes events to specific handlers
        """
        event_type = event_data.get('Event', 'Unknown')
        
        with PerformanceTimer(f"Handle AMI event: {event_type}"):
            # Route to specific handler based on event type
            if event_type == 'Newchannel':
                await AMIEventHandler.handle_new_channel(event_data)
            elif event_type == 'Hangup':
                await AMIEventHandler.handle_hangup(event_data)
            elif event_type == 'Dial':
                await AMIEventHandler.handle_dial(event_data)
            elif event_type == 'BridgeEnter':
                await AMIEventHandler.handle_bridge_enter(event_data)
            elif event_type == 'BridgeExit':
                await AMIEventHandler.handle_bridge_exit(event_data)
            elif event_type == 'QueueCallerJoin':
                await AMIEventHandler.handle_queue_caller_join(event_data)
            elif event_type == 'QueueCallerLeave':
                await AMIEventHandler.handle_queue_caller_leave(event_data)
            elif event_type == 'AgentConnect':
                await AMIEventHandler.handle_agent_connect(event_data)
            elif event_type == 'AgentComplete':
                await AMIEventHandler.handle_agent_complete(event_data)
            elif event_type == 'AgentCalled':
                await AMIEventHandler.handle_agent_called(event_data)
            elif event_type == 'AgentRingNoAnswer':
                await AMIEventHandler.handle_agent_ring_no_answer(event_data)
            elif event_type == 'AgentDump':
                await AMIEventHandler.handle_agent_dump(event_data)
            elif event_type == 'AgentCallbackLogin':
                await AMIEventHandler.handle_agent_callback_login(event_data)
            elif event_type == 'AgentCallbackLogoff':
                await AMIEventHandler.handle_agent_callback_logoff(event_data)
            elif event_type == 'AgentLogoff':
                await AMIEventHandler.handle_agent_logoff(event_data)
            elif event_type == 'PeerStatus':
                await AMIEventHandler.handle_peer_status(event_data)
            elif event_type == 'Registry':
                await AMIEventHandler.handle_registry(event_data)
            elif event_type == 'Newexten':
                await AMIEventHandler.handle_new_exten(event_data)
            elif event_type == 'Newstate':
                await AMIEventHandler.handle_new_state(event_data)
            elif event_type == 'VarSet':
                await AMIEventHandler.handle_var_set(event_data)
            elif event_type == 'Cdr':
                await AMIEventHandler.handle_cdr(event_data)
            elif event_type == 'MonitorStart':
                await AMIEventHandler.handle_monitor_start(event_data)
            elif event_type == 'MonitorStop':
                await AMIEventHandler.handle_monitor_stop(event_data)
            elif event_type == 'Hold':
                await AMIEventHandler.handle_hold(event_data)
            elif event_type == 'Unhold':
                await AMIEventHandler.handle_unhold(event_data)
            elif event_type == 'DTMF':
                await AMIEventHandler.handle_dtmf(event_data)
            else:
                # Log unhandled event types for debugging
                if event_type not in ['RTCPSent', 'RTCPReceived', 'Alarm', 'AlarmClear']:
                    logger.debug(f"Unhandled AMI event type: {event_type}")
    
    @staticmethod
    @handle_exceptions
    async def handle_new_channel(event_data: Dict[str, Any]):
        """Handle Newchannel event"""
        channel_name = event_data.get('Channel')
        unique_id = event_data.get('Uniqueid')
        caller_id = event_data.get('CallerIDNum')
        
        logger.info(f"New channel created: {channel_name} - Caller: {caller_id}")
        
        # Update channel tracking
        await AMIChannel.objects.aupdate_or_create(
            channel_name=channel_name,
            defaults={
                'unique_id': unique_id,
                'caller_id': caller_id,
                'caller_id_name': event_data.get('CallerIDName'),
                'state': event_data.get('ChannelState', 'Unknown'),
                'context': event_data.get('Context'),
                'extension': event_data.get('Exten'),
                'creation_time': timezone.now(),
                'is_active': True
            }
        )
    
    @staticmethod
    @handle_exceptions
    async def handle_hangup(event_data: Dict[str, Any]):
        """Handle Hangup event"""
        channel_name = event_data.get('Channel')
        unique_id = event_data.get('Uniqueid')
        cause = event_data.get('Cause', 'Unknown')
        
        logger.info(f"Channel hung up: {channel_name} - Cause: {cause}")
        
        # Update channel status
        await AMIChannel.objects.filter(
            channel_name=channel_name,
            unique_id=unique_id
        ).aupdate(
            state='Down',
            is_active=False,
            last_update=timezone.now()
        )
    
    @staticmethod
    @handle_exceptions
    async def handle_dial(event_data: Dict[str, Any]):
        """Handle Dial event"""
        dial_status = event_data.get('DialStatus')
        caller_id = event_data.get('CallerIDNum')
        connected_line = event_data.get('ConnectedLineNum')
        destination = event_data.get('DestChannel')
        
        if dial_status == 'ANSWER':
            logger.info(f"Call answered: {caller_id} -> {connected_line} via {destination}")
        elif dial_status == 'NOANSWER':
            logger.info(f"Call not answered: {caller_id} -> {connected_line}")
        elif dial_status == 'BUSY':
            logger.info(f"Call busy: {caller_id} -> {connected_line}")
        elif dial_status == 'CANCEL':
            logger.info(f"Call cancelled: {caller_id} -> {connected_line}")
        elif dial_status == 'CONGESTION':
            logger.info(f"Call congestion: {caller_id} -> {connected_line}")
    
    @staticmethod
    @handle_exceptions
    async def handle_bridge_enter(event_data: Dict[str, Any]):
        """Handle BridgeEnter event"""
        channel1 = event_data.get('Channel1')
        channel2 = event_data.get('Channel2')
        unique_id1 = event_data.get('Uniqueid1')
        unique_id2 = event_data.get('Uniqueid2')
        
        logger.debug(f"Channels bridged: {channel1} <-> {channel2}")
        
        # Update channel bridge information
        if channel1:
            await AMIChannel.objects.filter(channel_name=channel1).aupdate(
                bridged_channel=channel2,
                last_update=timezone.now()
            )
        if channel2:
            await AMIChannel.objects.filter(channel_name=channel2).aupdate(
                bridged_channel=channel1,
                last_update=timezone.now()
            )
    
    @staticmethod
    @handle_exceptions
    async def handle_bridge_exit(event_data: Dict[str, Any]):
        """Handle BridgeExit event"""
        channel1 = event_data.get('Channel1')
        channel2 = event_data.get('Channel2')
        
        logger.debug(f"Channels unbridged: {channel1} | {channel2}")
        
        # Clear channel bridge information
        if channel1:
            await AMIChannel.objects.filter(channel_name=channel1).aupdate(
                bridged_channel=None,
                last_update=timezone.now()
            )
        if channel2:
            await AMIChannel.objects.filter(channel_name=channel2).aupdate(
                bridged_channel=None,
                last_update=timezone.now()
            )
    
    @staticmethod
    @handle_exceptions
    async def handle_queue_caller_join(event_data: Dict[str, Any]):
        """Handle QueueCallerJoin event"""
        queue = event_data.get('Queue')
        caller_id = event_data.get('CallerIDNum')
        position = event_data.get('Position')
        count = event_data.get('Count')
        
        logger.info(f"Caller {caller_id} joined queue {queue} (position: {position}, count: {count})")
        
        # Update real-time queue statistics
        cache_key = CACHE_KEYS['QUEUE_STATS'].format(queue_name=queue)
        current_stats = cache.get(cache_key, {})
        current_stats['active_calls'] = int(count) if count else 0
        current_stats['longest_wait_position'] = int(position) if position else 0
        cache.set(cache_key, current_stats, 30)
    
    @staticmethod
    @handle_exceptions
    async def handle_queue_caller_leave(event_data: Dict[str, Any]):
        """Handle QueueCallerLeave event"""
        queue = event_data.get('Queue')
        caller_id = event_data.get('CallerIDNum')
        position = event_data.get('Position')
        count = event_data.get('Count')
        
        logger.info(f"Caller {caller_id} left queue {queue} (position: {position}, count: {count})")
        
        # Update real-time queue statistics
        cache_key = CACHE_KEYS['QUEUE_STATS'].format(queue_name=queue)
        current_stats = cache.get(cache_key, {})
        current_stats['active_calls'] = int(count) if count else 0
        cache.set(cache_key, current_stats, 30)
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_connect(event_data: Dict[str, Any]):
        """Handle AgentConnect event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        caller_id = event_data.get('CallerIDNum')
        hold_time = event_data.get('HoldTime')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} connected to call {caller_id} in queue {queue} (hold: {hold_time}s)")
            
            # Update agent status
            await AgentService.update_agent_status(agent_id, 'on_call')
            
            # Update cache
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            cache.set(cache_key, 'on_call', 300)
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_complete(event_data: Dict[str, Any]):
        """Handle AgentComplete event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        hold_time = event_data.get('HoldTime')
        talk_time = event_data.get('TalkTime')
        reason = event_data.get('Reason')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} completed call in queue {queue} (hold: {hold_time}s, talk: {talk_time}s, reason: {reason})")
            
            # Update agent status to wrap-up
            await AgentService.update_agent_status(agent_id, 'wrap_up')
            
            # Update cache
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            cache.set(cache_key, 'wrap_up', 300)
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_called(event_data: Dict[str, Any]):
        """Handle AgentCalled event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        caller_id = event_data.get('CallerIDNum')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} called for call {caller_id} in queue {queue}")
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_ring_no_answer(event_data: Dict[str, Any]):
        """Handle AgentRingNoAnswer event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        caller_id = event_data.get('CallerIDNum')
        ring_time = event_data.get('RingTime')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} ring no answer for call {caller_id} in queue {queue} (ring: {ring_time}s)")
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_dump(event_data: Dict[str, Any]):
        """Handle AgentDump event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        caller_id = event_data.get('CallerIDNum')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} dumped call {caller_id} in queue {queue}")
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_callback_login(event_data: Dict[str, Any]):
        """Handle AgentCallbackLogin event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} callback login to queue {queue}")
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_callback_logoff(event_data: Dict[str, Any]):
        """Handle AgentCallbackLogoff event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        reason = event_data.get('Reason')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} callback logoff from queue {queue} (reason: {reason})")
    
    @staticmethod
    @handle_exceptions
    async def handle_agent_logoff(event_data: Dict[str, Any]):
        """Handle AgentLogoff event"""
        agent = event_data.get('Agent')
        queue = event_data.get('Queue')
        
        if agent and 'Agent/' in agent:
            agent_id = agent.replace('Agent/', '')
            logger.info(f"Agent {agent_id} logged off from queue {queue}")
            
            # Update agent status
            await AgentService.update_agent_status(agent_id, 'logged_out')
            
            # Update cache
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            cache.set(cache_key, 'logged_out', 300)
    
    @staticmethod
    @handle_exceptions
    async def handle_peer_status(event_data: Dict[str, Any]):
        """Handle PeerStatus event"""
        peer = event_data.get('Peer')
        peer_status = event_data.get('PeerStatus')
        address = event_data.get('Address')
        
        logger.info(f"Peer status: {peer} - {peer_status} - {address}")
        
        # Update peer status
        await AMIPeer.objects.aupdate_or_create(
            peer_name=peer,
            defaults={
                'peer_type': 'SIP',  # Could be determined from peer name
                'ip_address': address,
                'status': peer_status,
                'is_registered': peer_status == 'Registered',
                'updated_at': timezone.now()
            }
        )
    
    @staticmethod
    @handle_exceptions
    async def handle_registry(event_data: Dict[str, Any]):
        """Handle Registry event"""
        host = event_data.get('Host')
        username = event_data.get('Username')
        status = event_data.get('Status')
        
        if host and username:
            peer_name = f"{username}@{host}"
            logger.info(f"Registry: {peer_name} - {status}")
            
            await AMIPeer.objects.aupdate_or_create(
                peer_name=peer_name,
                defaults={
                    'peer_type': 'SIP',
                    'ip_address': host,
                    'status': status,
                    'is_registered': status == 'Registered',
                    'updated_at': timezone.now()
                }
            )
    
    @staticmethod
    @handle_exceptions
    async def handle_new_exten(event_data: Dict[str, Any]):
        """Handle Newexten event"""
        context = event_data.get('Context')
        extension = event_data.get('Exten')
        priority = event_data.get('Priority')
        application = event_data.get('Application')
        
        logger.debug(f"New extension: {context} - {extension} - {priority} - {application}")
    
    @staticmethod
    @handle_exceptions
    async def handle_new_state(event_data: Dict[str, Any]):
        """Handle Newstate event"""
        channel = event_data.get('Channel')
        state = event_data.get('ChannelState')
        state_desc = event_data.get('ChannelStateDesc')
        
        logger.debug(f"Channel state: {channel} - {state} - {state_desc}")
        
        # Update channel state
        await AMIChannel.objects.filter(channel_name=channel).aupdate(
            state=state,
            last_update=timezone.now()
        )
    
    @staticmethod
    @handle_exceptions
    async def handle_var_set(event_data: Dict[str, Any]):
        """Handle VarSet event"""
        channel = event_data.get('Channel')
        variable = event_data.get('Variable')
        value = event_data.get('Value')
        
        # Handle specific variables of interest
        if variable == 'CDR(userfield)':
            logger.debug(f"CDR UserField set: {channel} = {value}")
        elif variable == 'QUEUE_MEMBER(name)':
            logger.debug(f"Queue member name set: {channel} = {value}")
    
    @staticmethod
    @handle_exceptions
    async def handle_cdr(event_data: Dict[str, Any]):
        """Handle Cdr event"""
        source = event_data.get('Source')
        destination = event_data.get('Destination')
        duration = event_data.get('Duration')
        billsec = event_data.get('BillableSeconds')
        disposition = event_data.get('Disposition')
        
        logger.info(f"CDR: {source} -> {destination} - {duration}s (billable: {billsec}s) - {disposition}")
    
    @staticmethod
    @handle_exceptions
    async def handle_monitor_start(event_data: Dict[str, Any]):
        """Handle MonitorStart event"""
        channel = event_data.get('Channel')
        
        logger.info(f"Monitoring started: {channel}")
    
    @staticmethod
    @handle_exceptions
    async def handle_monitor_stop(event_data: Dict[str, Any]):
        """Handle MonitorStop event"""
        channel = event_data.get('Channel')
        
        logger.info(f"Monitoring stopped: {channel}")
    
    @staticmethod
    @handle_exceptions
    async def handle_hold(event_data: Dict[str, Any]):
        """Handle Hold event"""
        channel = event_data.get('Channel')
        
        logger.info(f"Call placed on hold: {channel}")
    
    @staticmethod
    @handle_exceptions
    async def handle_unhold(event_data: Dict[str, Any]):
        """Handle Unhold event"""
        channel = event_data.get('Channel')
        
        logger.info(f"Call taken off hold: {channel}")
    
    @staticmethod
    @handle_exceptions
    async def handle_dtmf(event_data: Dict[str, Any]):
        """Handle DTMF event"""
        channel = event_data.get('Channel')
        digit = event_data.get('Digit')
        direction = event_data.get('Direction')
        
        logger.debug(f"DTMF: {channel} - {digit} - {direction}")