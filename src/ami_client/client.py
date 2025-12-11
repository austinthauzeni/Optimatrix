"""
AMI Client for Asterisk Manager Interface
"""
import asyncio
import logging
import socket
import time
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime
from django.utils import timezone
from django.core.cache import cache

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import timer_decorator, handle_exceptions, async_timer_decorator
from shared.constants import CACHE_KEYS

from .models import AMIConnection, AMIEvent, AMIEventFilter, AMIAction, AMIChannel, AMIPeer

logger = logging.getLogger(__name__)


class AMIClient:
    """
    Asterisk Manager Interface Client
    """
    
    def __init__(self, connection_config: Dict[str, Any] = None):
        self.connection_config = connection_config or {}
        self.socket = None
        self.reader = None
        self.writer = None
        self.connected = False
        self.authenticated = False
        self.event_handlers = {}
        self.action_handlers = {}
        self.pending_actions = {}
        self.last_ping = None
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 5
        self.reconnect_delay = 5
        self.event_buffer = []
        self.running = False
        
    async def connect(self, host: str = None, port: int = None, 
                     username: str = None, password: str = None) -> bool:
        """
        Connect to Asterisk AMI
        """
        with PerformanceTimer("AMI Connection"):
            try:
                # Use provided parameters or fall back to config
                host = host or self.connection_config.get('host', 'localhost')
                port = port or self.connection_config.get('port', 5038)
                username = username or self.connection_config.get('username', 'admin')
                password = password or self.connection_config.get('password', 'admin')
                
                logger.info(f"Connecting to AMI at {host}:{port} as {username}")
                
                # Create socket connection
                self.reader, self.writer = await asyncio.open_connection(host, port)
                self.connected = True
                
                # Wait for welcome message
                welcome = await self._read_response()
                if not welcome or 'Asterisk' not in welcome:
                    logger.error("Invalid welcome message from AMI")
                    await self.disconnect()
                    return False
                
                # Authenticate
                auth_success = await self._authenticate(username, password)
                if not auth_success:
                    logger.error("AMI authentication failed")
                    await self.disconnect()
                    return False
                
                self.authenticated = True
                self.reconnect_attempts = 0
                
                # Enable events
                await self._enable_events()
                
                logger.info("AMI connection established successfully")
                return True
                
            except Exception as e:
                logger.error(f"AMI connection failed: {e}")
                await self.disconnect()
                return False
    
    async def _authenticate(self, username: str, password: str) -> bool:
        """
        Authenticate with AMI
        """
        try:
            login_action = {
                'Action': 'Login',
                'Username': username,
                'Secret': password,
                'Events': 'on'
            }
            
            response = await self._send_action(login_action)
            return 'Success' in response and 'Message: Authentication accepted' in response
            
        except Exception as e:
            logger.error(f"AMI authentication error: {e}")
            return False
    
    async def _enable_events(self):
        """
        Enable AMI events
        """
        try:
            events_action = {
                'Action': 'Events',
                'EventMask': 'on'
            }
            
            await self._send_action(events_action)
            logger.debug("AMI events enabled")
            
        except Exception as e:
            logger.error(f"Error enabling AMI events: {e}")
    
    async def disconnect(self):
        """
        Disconnect from AMI
        """
        try:
            if self.writer:
                # Send logout action
                try:
                    logout_action = {'Action': 'Logoff'}
                    await self._send_action(logout_action, wait_for_response=False)
                except:
                    pass
                
                self.writer.close()
                await self.writer.wait_closed()
                
            self.connected = False
            self.authenticated = False
            self.reader = None
            self.writer = None
            
            logger.info("AMI disconnected")
            
        except Exception as e:
            logger.error(f"Error during AMI disconnect: {e}")
    
    async def start_listening(self):
        """
        Start listening for AMI events
        """
        if not self.connected or not self.authenticated:
            logger.error("Cannot start listening: not connected or authenticated")
            return False
        
        self.running = True
        logger.info("Starting AMI event listener")
        
        try:
            while self.running and self.connected:
                try:
                    # Read data from socket
                    data = await asyncio.wait_for(
                        self.reader.read(4096), 
                        timeout=1.0
                    )
                    
                    if not data:
                        # Connection closed
                        logger.warning("AMI connection closed by server")
                        self.connected = False
                        break
                    
                    # Process received data
                    await self._process_received_data(data.decode('utf-8'))
                    
                    # Handle ping/pong to keep connection alive
                    await self._handle_keepalive()
                    
                except asyncio.TimeoutError:
                    # No data received, continue
                    continue
                except Exception as e:
                    logger.error(f"Error in AMI listener: {e}")
                    break
                    
        except Exception as e:
            logger.error(f"AMI listener error: {e}")
        finally:
            self.running = False
            if self.connected:
                await self.disconnect()
    
    async def stop_listening(self):
        """
        Stop listening for AMI events
        """
        self.running = False
        logger.info("Stopping AMI event listener")
    
    async def _process_received_data(self, data: str):
        """
        Process received AMI data
        """
        try:
            lines = data.split('\r\n')
            current_event = {}
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                if line == '':
                    # End of event/response
                    if current_event:
                        await self._handle_ami_message(current_event)
                        current_event = {}
                elif ':' in line:
                    # Key-value pair
                    key, value = line.split(':', 1)
                    current_event[key.strip()] = value.strip()
                else:
                    # Continue previous line
                    pass
                    
            # Handle any remaining event
            if current_event:
                await self._handle_ami_message(current_event)
                
        except Exception as e:
            logger.error(f"Error processing AMI data: {e}")
    
    async def _handle_ami_message(self, message: Dict[str, str]):
        """
        Handle AMI message (event or response)
        """
        try:
            if 'Event' in message:
                # This is an event
                await self._handle_event(message)
            elif 'Response' in message:
                # This is a response to an action
                await self._handle_response(message)
            elif 'Message' in message:
                # This is a message
                logger.debug(f"AMI Message: {message.get('Message')}")
            else:
                # Unknown message type
                logger.debug(f"Unknown AMI message: {message}")
                
        except Exception as e:
            logger.error(f"Error handling AMI message: {e}")
    
    async def _handle_event(self, event_data: Dict[str, str]):
        """
        Handle AMI event
        """
        try:
            event_type = event_data.get('Event', 'Unknown')
            unique_id = event_data.get('Uniqueid')
            channel = event_data.get('Channel')
            
            # Log event for debugging
            if event_type not in ['VarSet', 'RTCPReceived', 'RTCPSent']:  # Skip noisy events
                logger.debug(f"AMI Event: {event_type} - Channel: {channel} - UniqueID: {unique_id}")
            
            # Save event to database
            await self._save_ami_event(event_data)
            
            # Process event based on type
            await self._process_event_by_type(event_data)
            
            # Call registered event handlers
            await self._call_event_handlers(event_type, event_data)
            
        except Exception as e:
            logger.error(f"Error handling AMI event: {e}")
    
    async def _handle_response(self, response_data: Dict[str, str]):
        """
        Handle AMI response
        """
        try:
            action_id = response_data.get('ActionID')
            response = response_data.get('Response')
            message = response_data.get('Message')
            
            if action_id and action_id in self.pending_actions:
                # Complete the pending action
                pending_action = self.pending_actions[action_id]
                pending_action['response'] = response_data
                pending_action['event'].set()
                
                logger.debug(f"AMI Response: {response} - {message} - ActionID: {action_id}")
                
        except Exception as e:
            logger.error(f"Error handling AMI response: {e}")
    
    async def _save_ami_event(self, event_data: Dict[str, str]):
        """
        Save AMI event to database
        """
        try:
            event_type = event_data.get('Event', 'Unknown')
            unique_id = event_data.get('Uniqueid')
            channel = event_data.get('Channel')
            caller_id = event_data.get('CallerIDNum')
            extension = event_data.get('Exten')
            queue = event_data.get('Queue')
            agent = event_data.get('Interface')
            
            # Extract agent from interface if it's in Agent/ format
            if agent and 'Agent/' in agent:
                agent = agent.replace('Agent/', '')
            
            await AMIEvent.objects.acreate(
                event_type=event_type,
                event_name=event_type,
                timestamp=timezone.now(),
                unique_id=unique_id,
                channel=channel,
                caller_id=caller_id,
                extension=extension,
                queue=queue,
                agent=agent,
                event_data=event_data
            )
            
        except Exception as e:
            logger.error(f"Error saving AMI event: {e}")
    
    async def _process_event_by_type(self, event_data: Dict[str, str]):
        """
        Process event based on its type
        """
        event_type = event_data.get('Event', 'Unknown')
        
        try:
            if event_type == 'Newchannel':
                await self._handle_new_channel(event_data)
            elif event_type == 'Hangup':
                await self._handle_hangup(event_data)
            elif event_type == 'BridgeEnter':
                await self._handle_bridge_enter(event_data)
            elif event_type == 'BridgeExit':
                await self._handle_bridge_exit(event_data)
            elif event_type == 'Dial':
                await self._handle_dial(event_data)
            elif event_type == 'QueueCallerJoin':
                await self._handle_queue_caller_join(event_data)
            elif event_type == 'QueueCallerLeave':
                await self._handle_queue_caller_leave(event_data)
            elif event_type == 'AgentConnected':
                await self._handle_agent_connected(event_data)
            elif event_type == 'AgentComplete':
                await self._handle_agent_complete(event_data)
            elif event_type == 'PeerStatus':
                await self._handle_peer_status(event_data)
            elif event_type == 'Registry':
                await self._handle_registry(event_data)
            elif event_type == 'VarSet' and event_data.get('Variable') == 'CDR(userfield)':
                await self._handle_cdr_userfield(event_data)
                
        except Exception as e:
            logger.error(f"Error processing event {event_type}: {e}")
    
    async def _handle_new_channel(self, event_data: Dict[str, str]):
        """Handle Newchannel event"""
        try:
            channel_name = event_data.get('Channel')
            unique_id = event_data.get('Uniqueid')
            caller_id = event_data.get('CallerIDNum')
            caller_id_name = event_data.get('CallerIDName')
            state = event_data.get('ChannelState')
            context = event_data.get('Context')
            extension = event_data.get('Exten')
            
            # Create or update channel
            await AMIChannel.objects.aupdate_or_create(
                channel_name=channel_name,
                defaults={
                    'unique_id': unique_id,
                    'caller_id': caller_id,
                    'caller_id_name': caller_id_name,
                    'state': state,
                    'context': context,
                    'extension': extension,
                    'creation_time': timezone.now(),
                    'is_active': True
                }
            )
            
            logger.debug(f"New channel: {channel_name} - {caller_id}")
            
        except Exception as e:
            logger.error(f"Error handling Newchannel event: {e}")
    
    async def _handle_hangup(self, event_data: Dict[str, str]):
        """Handle Hangup event"""
        try:
            channel_name = event_data.get('Channel')
            unique_id = event_data.get('Uniqueid')
            cause = event_data.get('Cause')
            
            # Update channel status
            await AMIChannel.objects.filter(
                channel_name=channel_name,
                unique_id=unique_id
            ).aupdate(
                state='Down',
                is_active=False,
                last_update=timezone.now()
            )
            
            logger.debug(f"Channel hung up: {channel_name} - Cause: {cause}")
            
        except Exception as e:
            logger.error(f"Error handling Hangup event: {e}")
    
    async def _handle_bridge_enter(self, event_data: Dict[str, str]):
        """Handle BridgeEnter event"""
        try:
            channel1 = event_data.get('Channel1')
            channel2 = event_data.get('Channel2')
            unique_id1 = event_data.get('Uniqueid1')
            unique_id2 = event_data.get('Uniqueid2')
            
            # Update channels to show they're bridged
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
            
            logger.debug(f"Channels bridged: {channel1} <-> {channel2}")
            
        except Exception as e:
            logger.error(f"Error handling BridgeEnter event: {e}")
    
    async def _handle_bridge_exit(self, event_data: Dict[str, str]):
        """Handle BridgeExit event"""
        try:
            channel1 = event_data.get('Channel1')
            channel2 = event_data.get('Channel2')
            unique_id1 = event_data.get('Uniqueid1')
            unique_id2 = event_data.get('Uniqueid2')
            
            # Update channels to remove bridge information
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
            
            logger.debug(f"Channels unbridged: {channel1} | {channel2}")
            
        except Exception as e:
            logger.error(f"Error handling BridgeExit event: {e}")
    
    async def _handle_dial(self, event_data: Dict[str, str]):
        """Handle Dial event"""
        try:
            dial_status = event_data.get('DialStatus')
            caller_id = event_data.get('CallerIDNum')
            connected_line = event_data.get('ConnectedLineNum')
            
            if dial_status == 'ANSWER':
                logger.debug(f"Dial answered: {caller_id} -> {connected_line}")
            elif dial_status == 'NOANSWER':
                logger.debug(f"Dial no answer: {caller_id} -> {connected_line}")
            elif dial_status == 'BUSY':
                logger.debug(f"Dial busy: {caller_id} -> {connected_line}")
                
        except Exception as e:
            logger.error(f"Error handling Dial event: {e}")
    
    async def _handle_queue_caller_join(self, event_data: Dict[str, str]):
        """Handle QueueCallerJoin event"""
        try:
            queue = event_data.get('Queue')
            caller_id = event_data.get('CallerIDNum')
            position = event_data.get('Position')
            count = event_data.get('Count')
            
            logger.info(f"Caller {caller_id} joined queue {queue} (position: {position}, count: {count})")
            
            # Update real-time queue statistics cache
            cache_key = CACHE_KEYS['QUEUE_STATS'].format(queue_name=queue)
            current_stats = cache.get(cache_key, {})
            current_stats['active_calls'] = int(count) if count else 0
            cache.set(cache_key, current_stats, 30)
            
        except Exception as e:
            logger.error(f"Error handling QueueCallerJoin event: {e}")
    
    async def _handle_queue_caller_leave(self, event_data: Dict[str, str]):
        """Handle QueueCallerLeave event"""
        try:
            queue = event_data.get('Queue')
            caller_id = event_data.get('CallerIDNum')
            position = event_data.get('Position')
            count = event_data.get('Count')
            
            logger.info(f"Caller {caller_id} left queue {queue} (position: {position}, count: {count})")
            
            # Update real-time queue statistics cache
            cache_key = CACHE_KEYS['QUEUE_STATS'].format(queue_name=queue)
            current_stats = cache.get(cache_key, {})
            current_stats['active_calls'] = int(count) if count else 0
            cache.set(cache_key, current_stats, 30)
            
        except Exception as e:
            logger.error(f"Error handling QueueCallerLeave event: {e}")
    
    async def _handle_agent_connected(self, event_data: Dict[str, str]):
        """Handle AgentConnected event"""
        try:
            agent = event_data.get('Agent')
            queue = event_data.get('Queue')
            caller_id = event_data.get('CallerIDNum')
            
            if agent and 'Agent/' in agent:
                agent_id = agent.replace('Agent/', '')
                logger.info(f"Agent {agent_id} connected to call {caller_id} in queue {queue}")
                
                # Update agent status in cache
                cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
                cache.set(cache_key, 'on_call', 300)
                
        except Exception as e:
            logger.error(f"Error handling AgentConnected event: {e}")
    
    async def _handle_agent_complete(self, event_data: Dict[str, str]):
        """Handle AgentComplete event"""
        try:
            agent = event_data.get('Agent')
            queue = event_data.get('Queue')
            hold_time = event_data.get('HoldTime')
            talk_time = event_data.get('TalkTime')
            
            if agent and 'Agent/' in agent:
                agent_id = agent.replace('Agent/', '')
                logger.info(f"Agent {agent_id} completed call in queue {queue} (hold: {hold_time}s, talk: {talk_time}s)")
                
                # Update agent status in cache
                cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
                cache.set(cache_key, 'wrap_up', 300)
                
        except Exception as e:
            logger.error(f"Error handling AgentComplete event: {e}")
    
    async def _handle_peer_status(self, event_data: Dict[str, str]):
        """Handle PeerStatus event"""
        try:
            peer = event_data.get('Peer')
            peer_status = event_data.get('PeerStatus')
            peer_type = 'SIP'  # Default, could be extracted from peer name
            
            if peer:
                # Update peer status
                await AMIPeer.objects.aupdate_or_create(
                    peer_name=peer,
                    defaults={
                        'peer_type': peer_type,
                        'status': peer_status,
                        'is_registered': peer_status == 'Registered',
                        'updated_at': timezone.now()
                    }
                )
                
                logger.debug(f"Peer status: {peer} - {peer_status}")
                
        except Exception as e:
            logger.error(f"Error handling PeerStatus event: {e}")
    
    async def _handle_registry(self, event_data: Dict[str, str]):
        """Handle Registry event"""
        try:
            host = event_data.get('Host')
            username = event_data.get('Username')
            status = event_data.get('Status')
            
            if host and username:
                peer_name = f"{username}@{host}"
                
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
                
        except Exception as e:
            logger.error(f"Error handling Registry event: {e}")
    
    async def _handle_cdr_userfield(self, event_data: Dict[str, str]):
        """Handle CDR userfield variable set"""
        try:
            channel = event_data.get('Channel')
            value = event_data.get('Value')
            
            if channel and value:
                logger.debug(f"CDR UserField set: {channel} = {value}")
                
        except Exception as e:
            logger.error(f"Error handling CDR userfield event: {e}")
    
    async def _handle_keepalive(self):
        """
        Handle connection keepalive
        """
        try:
            current_time = time.time()
            
            # Send ping every 60 seconds
            if not self.last_ping or (current_time - self.last_ping) > 60:
                await self._send_ping()
                self.last_ping = current_time
                
        except Exception as e:
            logger.error(f"Error in keepalive: {e}")
    
    async def _send_ping(self):
        """
        Send ping to keep connection alive
        """
        try:
            ping_action = {'Action': 'Ping'}
            await self._send_action(ping_action, wait_for_response=False)
            logger.debug("AMI ping sent")
            
        except Exception as e:
            logger.error(f"Error sending AMI ping: {e}")
    
    async def _send_action(self, action: Dict[str, str], wait_for_response: bool = True, 
                          timeout: int = 30) -> Optional[Dict[str, str]]:
        """
        Send AMI action and optionally wait for response
        """
        try:
            # Generate action ID if not provided
            if 'ActionID' not in action:
                action['ActionID'] = OptimaxUtils.generate_unique_id('action_')
            
            action_id = action['ActionID']
            
            # Build action string
            action_lines = []
            for key, value in action.items():
                action_lines.append(f"{key}: {value}")
            action_lines.append('\r\n')
            
            action_str = '\r\n'.join(action_lines)
            
            # Send action
            self.writer.write(action_str.encode('utf-8'))
            await self.writer.drain()
            
            logger.debug(f"AMI action sent: {action.get('Action')} - ID: {action_id}")
            
            if wait_for_response:
                # Wait for response
                response_event = asyncio.Event()
                self.pending_actions[action_id] = {
                    'event': response_event,
                    'response': None
                }
                
                try:
                    await asyncio.wait_for(response_event.wait(), timeout=timeout)
                    
                    # Get response
                    response_data = self.pending_actions[action_id]['response']
                    del self.pending_actions[action_id]
                    
                    return response_data
                    
                except asyncio.TimeoutError:
                    logger.warning(f"AMI action timeout: {action.get('Action')} - ID: {action_id}")
                    if action_id in self.pending_actions:
                        del self.pending_actions[action_id]
                    return None
                    
            return None
            
        except Exception as e:
            logger.error(f"Error sending AMI action: {e}")
            return None
    
    async def _read_response(self, timeout: int = 5) -> str:
        """
        Read response from AMI
        """
        try:
            data = await asyncio.wait_for(
                self.reader.read(4096), 
                timeout=timeout
            )
            return data.decode('utf-8')
        except asyncio.TimeoutError:
            return ""
        except Exception as e:
            logger.error(f"Error reading AMI response: {e}")
            return ""
    
    def register_event_handler(self, event_type: str, handler: Callable):
        """
        Register event handler for specific event type
        """
        if event_type not in self.event_handlers:
            self.event_handlers[event_type] = []
        
        self.event_handlers[event_type].append(handler)
        logger.debug(f"Registered handler for event type: {event_type}")
    
    def unregister_event_handler(self, event_type: str, handler: Callable):
        """
        Unregister event handler
        """
        if event_type in self.event_handlers and handler in self.event_handlers[event_type]:
            self.event_handlers[event_type].remove(handler)
            logger.debug(f"Unregistered handler for event type: {event_type}")
    
    async def _call_event_handlers(self, event_type: str, event_data: Dict[str, str]):
        """
        Call registered event handlers
        """
        if event_type in self.event_handlers:
            for handler in self.event_handlers[event_type]:
                try:
                    await handler(event_data)
                except Exception as e:
                    logger.error(f"Error in event handler for {event_type}: {e}")
    
    # Public methods for sending AMI actions
    
    async def originate_call(self, channel: str, extension: str, context: str = 'default', 
                           caller_id: str = None, timeout: int = 30000) -> Dict[str, Any]:
        """
        Originate a call
        """
        action = {
            'Action': 'Originate',
            'Channel': channel,
            'Exten': extension,
            'Context': context,
            'Priority': 1,
            'Timeout': timeout,
            'Async': 'yes'
        }
        
        if caller_id:
            action['CallerID'] = caller_id
        
        return await self._send_action(action)
    
    async def hangup_call(self, channel: str) -> Dict[str, Any]:
        """
        Hangup a call
        """
        action = {
            'Action': 'Hangup',
            'Channel': channel
        }
        
        return await self._send_action(action)
    
    async def queue_add(self, queue: str, interface: str, penalty: int = 0, 
                       paused: bool = False) -> Dict[str, Any]:
        """
        Add member to queue
        """
        action = {
            'Action': 'QueueAdd',
            'Queue': queue,
            'Interface': interface,
            'Penalty': penalty,
            'Paused': 1 if paused else 0
        }
        
        return await self._send_action(action)
    
    async def queue_remove(self, queue: str, interface: str) -> Dict[str, Any]:
        """
        Remove member from queue
        """
        action = {
            'Action': 'QueueRemove',
            'Queue': queue,
            'Interface': interface
        }
        
        return await self._send_action(action)
    
    async def pause_queue_member(self, queue: str, interface: str, 
                               reason: str = '') -> Dict[str, Any]:
        """
        Pause queue member
        """
        action = {
            'Action': 'Pause',
            'Queue': queue,
            'Interface': interface,
            'Paused': 1,
            'Reason': reason
        }
        
        return await self._send_action(action)
    
    async def unpause_queue_member(self, queue: str, interface: str) -> Dict[str, Any]:
        """
        Unpause queue member
        """
        action = {
            'Action': 'Pause',
            'Queue': queue,
            'Interface': interface,
            'Paused': 0
        }
        
        return await self._send_action(action)
    
    async def redirect_call(self, channel: str, extension: str, context: str = 'default', 
                          priority: int = 1) -> Dict[str, Any]:
        """
        Redirect a call
        """
        action = {
            'Action': 'Redirect',
            'Channel': channel,
            'Exten': extension,
            'Context': context,
            'Priority': priority
        }
        
        return await self._send_action(action)
    
    async def start_monitor(self, channel: str, file_prefix: str = None) -> Dict[str, Any]:
        """
        Start monitoring a channel
        """
        action = {
            'Action': 'Monitor',
            'Channel': channel,
            'Format': 'wav',
            'Mix': 'yes'
        }
        
        if file_prefix:
            action['File'] = file_prefix
        
        return await self._send_action(action)
    
    async def stop_monitor(self, channel: str) -> Dict[str, Any]:
        """
        Stop monitoring a channel
        """
        action = {
            'Action': 'StopMonitor',
            'Channel': channel
        }
        
        return await self._send_action(action)
    
    async def get_channel_status(self, channel: str = None) -> Dict[str, Any]:
        """
        Get channel status
        """
        action = {
            'Action': 'Status'
        }
        
        if channel:
            action['Channel'] = channel
        
        return await self._send_action(action)
    
    async def get_queue_status(self, queue: str = None) -> Dict[str, Any]:
        """
        Get queue status
        """
        action = {
            'Action': 'QueueStatus'
        }
        
        if queue:
            action['Queue'] = queue
        
        return await self._send_action(action)
    
    async def execute_cli_command(self, command: str) -> Dict[str, Any]:
        """
        Execute CLI command
        """
        action = {
            'Action': 'Command',
            'Command': command
        }
        
        return await self._send_action(action)
    
    async def get_variable(self, channel: str, variable: str) -> Dict[str, Any]:
        """
        Get channel variable
        """
        action = {
            'Action': 'GetVar',
            'Channel': channel,
            'Variable': variable
        }
        
        return await self._send_action(action)
    
    async def set_variable(self, channel: str, variable: str, value: str) -> Dict[str, Any]:
        """
        Set channel variable
        """
        action = {
            'Action': 'SetVar',
            'Channel': channel,
            'Variable': variable,
            'Value': value
        }
        
        return await self._send_action(action)
    
    def get_connection_status(self) -> Dict[str, Any]:
        """
        Get connection status
        """
        return {
            'connected': self.connected,
            'authenticated': self.authenticated,
            'running': self.running,
            'reconnect_attempts': self.reconnect_attempts,
            'pending_actions': len(self.pending_actions),
            'event_handlers': len(self.event_handlers)
        }