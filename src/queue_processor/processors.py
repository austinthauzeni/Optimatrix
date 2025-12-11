"""
Queue log processor for Asterisk queue_log events
"""
import asyncio
import logging
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional
from django.utils import timezone
from django.db import transaction
from django.core.cache import cache

from shared.utils import OptimaxUtils, PerformanceTimer
from shared.decorators import timer_decorator, handle_exceptions, cache_result
from shared.constants import QUEUE_EVENT_TYPES, CALL_STATUS, AGENT_STATUS, CACHE_KEYS

from .models import QueueEvent, CallSession, Queue, Agent, QueueStats, AgentStats

logger = logging.getLogger(__name__)


class QueueLogProcessor:
    """
    Main processor for Asterisk queue_log events
    """
    
    def __init__(self, queue_log_path: str = None):
        from django.conf import settings
        self.queue_log_path = Path(queue_log_path or settings.OPTIMAX_CONFIG['QUEUE_LOG_PATH'])
        self.active_sessions = {}
        self.running = False
        self.last_file_position = 0
        self.processed_count = 0
        self.error_count = 0
        
    async def start_monitoring(self):
        """Start monitoring queue_log file for changes"""
        logger.info(f"Starting queue log monitoring: {self.queue_log_path}")
        
        if not self.queue_log_path.exists():
            logger.error(f"Queue log file not found: {self.queue_log_path}")
            return False
            
        self.running = True
        self.last_file_position = self._get_file_size()
        
        try:
            while self.running:
                await self._check_for_updates()
                await asyncio.sleep(1)  # Check every second
                
        except Exception as e:
            logger.error(f"Error in queue log monitoring: {e}")
            self.running = False
            return False
            
        return True
    
    async def stop_monitoring(self):
        """Stop monitoring queue_log file"""
        logger.info("Stopping queue log monitoring")
        self.running = False
    
    async def _check_for_updates(self):
        """Check for new lines in queue_log file"""
        try:
            current_size = self._get_file_size()
            
            if current_size < self.last_file_position:
                # File was rotated or truncated
                logger.info("Queue log file was rotated, resetting position")
                self.last_file_position = 0
            
            if current_size > self.last_file_position:
                # New data available
                await self._process_new_lines(self.last_file_position, current_size)
                self.last_file_position = current_size
                
        except Exception as e:
            logger.error(f"Error checking for queue log updates: {e}")
            self.error_count += 1
    
    def _get_file_size(self) -> int:
        """Get current file size"""
        try:
            return self.queue_log_path.stat().st_size
        except OSError:
            return 0
    
    async def _process_new_lines(self, start_pos: int, end_pos: int):
        """Process new lines in queue_log file"""
        try:
            with open(self.queue_log_path, 'r', encoding='utf-8', errors='ignore') as file:
                file.seek(start_pos)
                
                while True:
                    line = file.readline()
                    if not line:
                        break
                        
                    line = line.strip()
                    if line:
                        await self.process_line(line)
                        
        except Exception as e:
            logger.error(f"Error processing new queue log lines: {e}")
    
    @handle_exceptions(default_response=None)
    async def process_line(self, line: str):
        """Process a single queue_log line"""
        with PerformanceTimer(f"Process queue line: {line[:50]}..."):
            try:
                parts = line.split('|')
                if len(parts) < 5:
                    logger.warning(f"Invalid queue log line format: {line}")
                    return
                    
                timestamp_str, call_id, queue_name, event_type, data = parts[0], parts[1], parts[2], parts[3], parts[4]
                
                # Parse timestamp
                timestamp = OptimaxUtils.parse_asterisk_timestamp(timestamp_str)
                if not timestamp:
                    logger.warning(f"Invalid timestamp in queue log: {timestamp_str}")
                    return
                
                event_data = {
                    'timestamp': timestamp,
                    'call_id': call_id,
                    'queue': queue_name,
                    'event_type': event_type,
                    'data': data,
                    'raw_line': line
                }
                
                # Save raw event to database
                await self._save_queue_event(event_data)
                
                # Process event based on type
                await self._route_event(event_type, event_data)
                
                self.processed_count += 1
                
                # Update cache for real-time dashboards
                await self._update_realtime_cache(event_data)
                
            except Exception as e:
                logger.error(f"Error processing queue log line: {e}")
                self.error_count += 1
    
    async def _save_queue_event(self, event_data: Dict[str, Any]):
        """Save queue event to database"""
        try:
            # Extract agent from data if present
            agent = self._extract_agent_from_data(event_data['data'], event_data['event_type'])
            
            await QueueEvent.objects.acreate(
                timestamp=event_data['timestamp'],
                call_id=event_data['call_id'],
                queue=event_data['queue'],
                event_type=event_data['event_type'],
                agent=agent,
                data={'raw_data': event_data['data']}
            )
            
        except Exception as e:
            logger.error(f"Error saving queue event: {e}")
    
    def _extract_agent_from_data(self, data: str, event_type: str) -> Optional[str]:
        """Extract agent information from event data"""
        try:
            if event_type in ['CONNECT', 'COMPLETEAGENT']:
                # Data format: "Agent/1001,5" or "SIP/1001-00000001"
                if 'Agent/' in data:
                    return data.split(',')[0].replace('Agent/', '')
                elif 'SIP/' in data:
                    return data.split('-')[0].replace('SIP/', '')
            elif event_type in ['PAUSE', 'UNPAUSE']:
                # Data format: "Agent/1001"
                if 'Agent/' in data:
                    return data.replace('Agent/', '')
        except Exception as e:
            logger.debug(f"Error extracting agent from data: {e}")
        
        return None
    
    async def _route_event(self, event_type: str, event_data: Dict[str, Any]):
        """Route events to appropriate handlers"""
        event_handlers = {
            QUEUE_EVENT_TYPES['ENTERQUEUE']: self._handle_enter_queue,
            QUEUE_EVENT_TYPES['CONNECT']: self._handle_connect,
            QUEUE_EVENT_TYPES['ABANDON']: self._handle_abandon,
            QUEUE_EVENT_TYPES['COMPLETECALLER']: self._handle_complete,
            QUEUE_EVENT_TYPES['COMPLETEAGENT']: self._handle_complete,
            QUEUE_EVENT_TYPES['RINGNOANSWER']: self._handle_ring_no_answer,
            QUEUE_EVENT_TYPES['RINGING']: self._handle_ringing,
            QUEUE_EVENT_TYPES['PAUSE']: self._handle_pause,
            QUEUE_EVENT_TYPES['UNPAUSE']: self._handle_unpause,
            QUEUE_EVENT_TYPES['HANGUP']: self._handle_hangup,
        }
        
        handler = event_handlers.get(event_type)
        if handler:
            await handler(event_data)
        else:
            logger.debug(f"No handler for event type: {event_type}")
    
    async def _handle_enter_queue(self, event_data: Dict[str, Any]):
        """Handle ENTERQUEUE event - call enters queue"""
        try:
            # Extract caller ID from data if available
            caller_info = self._extract_caller_info(event_data['data'])
            
            session, created = await CallSession.objects.aget_or_create(
                call_id=event_data['call_id'],
                defaults={
                    'queue': event_data['queue'],
                    'caller_id': caller_info.get('caller_id'),
                    'caller_name': caller_info.get('caller_name'),
                    'start_time': event_data['timestamp'],
                    'status': CALL_STATUS['QUEUED']
                }
            )
            
            if created:
                logger.info(f"Call {event_data['call_id']} entered queue {event_data['queue']}")
                
                # Update active sessions cache
                self.active_sessions[event_data['call_id']] = {
                    'queue': event_data['queue'],
                    'status': CALL_STATUS['QUEUED'],
                    'start_time': event_data['timestamp']
                }
                
        except Exception as e:
            logger.error(f"Error handling ENTERQUEUE event: {e}")
    
    async def _handle_connect(self, event_data: Dict[str, Any]):
        """Handle CONNECT event - call connected to agent"""
        try:
            agent = self._extract_agent_from_data(event_data['data'], event_data['event_type'])
            
            # Update call session
            session = await CallSession.objects.aget(call_id=event_data['call_id'])
            session.agent = agent
            session.status = CALL_STATUS['CONNECTED']
            
            # Calculate wait time
            wait_time = int((event_data['timestamp'] - session.start_time).total_seconds())
            session.wait_time = wait_time
            
            await session.asave()
            
            # Update agent status
            if agent:
                await self._update_agent_status(agent, AGENT_STATUS['ON_CALL'], event_data['call_id'])
            
            logger.info(f"Call {event_data['call_id']} connected to agent {agent}")
            
            # Update active sessions
            if event_data['call_id'] in self.active_sessions:
                self.active_sessions[event_data['call_id']].update({
                    'status': CALL_STATUS['CONNECTED'],
                    'agent': agent,
                    'connect_time': event_data['timestamp']
                })
                
        except CallSession.DoesNotExist:
            logger.warning(f"Call session not found for CONNECT: {event_data['call_id']}")
        except Exception as e:
            logger.error(f"Error handling CONNECT event: {e}")
    
    async def _handle_abandon(self, event_data: Dict[str, Any]):
        """Handle ABANDON event - call abandoned"""
        try:
            session = await CallSession.objects.aget(call_id=event_data['call_id'])
            session.end_time = event_data['timestamp']
            session.status = CALL_STATUS['ABANDONED']
            session.calculate_duration()
            await session.asave()
            
            # Reset agent status if applicable
            if session.agent:
                await self._update_agent_status(session.agent, AGENT_STATUS['AVAILABLE'])
            
            logger.info(f"Call {event_data['call_id']} abandoned after {session.duration} seconds")
            
            # Remove from active sessions
            self.active_sessions.pop(event_data['call_id'], None)
            
        except CallSession.DoesNotExist:
            logger.warning(f"Call session not found for ABANDON: {event_data['call_id']}")
        except Exception as e:
            logger.error(f"Error handling ABANDON event: {e}")
    
    async def _handle_complete(self, event_data: Dict[str, Any]):
        """Handle COMPLETE events - call completed"""
        try:
            session = await CallSession.objects.aget(call_id=event_data['call_id'])
            session.end_time = event_data['timestamp']
            session.status = CALL_STATUS['COMPLETED']
            session.calculate_duration()
            await session.asave()
            
            # Update agent status to wrap-up
            if session.agent:
                await self._update_agent_status(session.agent, AGENT_STATUS['WRAP_UP'])
            
            logger.info(f"Call {event_data['call_id']} completed after {session.duration} seconds")
            
            # Remove from active sessions
            self.active_sessions.pop(event_data['call_id'], None)
            
        except CallSession.DoesNotExist:
            logger.warning(f"Call session not found for COMPLETE: {event_data['call_id']}")
        except Exception as e:
            logger.error(f"Error handling COMPLETE event: {e}")
    
    async def _handle_ring_no_answer(self, event_data: Dict[str, Any]):
        """Handle RINGNOANSWER event - ring with no answer"""
        try:
            session = await CallSession.objects.aget(call_id=event_data['call_id'])
            session.status = CALL_STATUS['MISSED']
            session.end_time = event_data['timestamp']
            session.calculate_duration()
            await session.asave()
            
            logger.info(f"Call {event_data['call_id']} missed (ring no answer)")
            
            # Remove from active sessions
            self.active_sessions.pop(event_data['call_id'], None)
            
        except CallSession.DoesNotExist:
            logger.warning(f"Call session not found for RINGNOANSWER: {event_data['call_id']}")
        except Exception as e:
            logger.error(f"Error handling RINGNOANSWER event: {e}")
    
    async def _handle_ringing(self, event_data: Dict[str, Any]):
        """Handle RINGING event - call is ringing"""
        try:
            session = await CallSession.objects.aget(call_id=event_data['call_id'])
            session.status = CALL_STATUS['RINGING']
            await session.asave()
            
            logger.debug(f"Call {event_data['call_id']} is ringing")
            
            # Update active sessions
            if event_data['call_id'] in self.active_sessions:
                self.active_sessions[event_data['call_id']]['status'] = CALL_STATUS['RINGING']
                
        except CallSession.DoesNotExist:
            logger.warning(f"Call session not found for RINGING: {event_data['call_id']}")
        except Exception as e:
            logger.error(f"Error handling RINGING event: {e}")
    
    async def _handle_pause(self, event_data: Dict[str, Any]):
        """Handle PAUSE event - agent paused"""
        try:
            agent = self._extract_agent_from_data(event_data['data'], event_data['event_type'])
            if agent:
                await self._update_agent_status(agent, AGENT_STATUS['PAUSED'])
                logger.info(f"Agent {agent} paused")
                
        except Exception as e:
            logger.error(f"Error handling PAUSE event: {e}")
    
    async def _handle_unpause(self, event_data: Dict[str, Any]):
        """Handle UNPAUSE event - agent unpaused"""
        try:
            agent = self._extract_agent_from_data(event_data['data'], event_data['event_type'])
            if agent:
                await self._update_agent_status(agent, AGENT_STATUS['AVAILABLE'])
                logger.info(f"Agent {agent} unpaused")
                
        except Exception as e:
            logger.error(f"Error handling UNPAUSE event: {e}")
    
    async def _handle_hangup(self, event_data: Dict[str, Any]):
        """Handle HANGUP event - call hung up"""
        try:
            # Check if we have an active session for this call
            if event_data['call_id'] in self.active_sessions:
                session_data = self.active_sessions[event_data['call_id']]
                
                # If call was connected, mark as completed
                if session_data['status'] == CALL_STATUS['CONNECTED']:
                    await self._handle_complete(event_data)
                else:
                    # Otherwise mark as abandoned
                    await self._handle_abandon(event_data)
                    
        except Exception as e:
            logger.error(f"Error handling HANGUP event: {e}")
    
    def _extract_caller_info(self, data: str) -> Dict[str, str]:
        """Extract caller ID and name from event data"""
        try:
            # Data format: "+1234567890,John Doe"
            if ',' in data:
                parts = data.split(',', 1)
                return {
                    'caller_id': parts[0].strip(),
                    'caller_name': parts[1].strip() if len(parts) > 1 else None
                }
            else:
                return {'caller_id': data.strip()}
        except Exception:
            return {'caller_id': data}
    
    async def _update_agent_status(self, agent_id: str, status: str, call_id: str = None):
        """Update agent status in database"""
        try:
            agent = await Agent.objects.aget(agent_id=agent_id)
            agent.status = status
            
            if call_id and status == AGENT_STATUS['ON_CALL']:
                call_session = await CallSession.objects.aget(call_id=call_id)
                agent.current_call = call_session
            elif status != AGENT_STATUS['ON_CALL']:
                agent.current_call = None
                
            await agent.asave()
            
            # Update cache
            cache_key = CACHE_KEYS['AGENT_STATUS'].format(agent_id=agent_id)
            cache.set(cache_key, status, 300)  # Cache for 5 minutes
            
        except Agent.DoesNotExist:
            logger.warning(f"Agent not found: {agent_id}")
        except Exception as e:
            logger.error(f"Error updating agent status: {e}")
    
    async def _update_realtime_cache(self, event_data: Dict[str, Any]):
        """Update real-time cache for dashboards"""
        try:
            # Update active calls count
            active_calls = len(self.active_sessions)
            cache.set(CACHE_KEYS['ACTIVE_CALLS'], active_calls, 30)  # Cache for 30 seconds
            
            # Update queue-specific stats
            queue_key = CACHE_KEYS['QUEUE_STATS'].format(queue_name=event_data['queue'])
            queue_stats = await self._get_queue_realtime_stats(event_data['queue'])
            cache.set(queue_key, queue_stats, 30)  # Cache for 30 seconds
            
        except Exception as e:
            logger.debug(f"Error updating real-time cache: {e}")
    
    async def _get_queue_realtime_stats(self, queue_name: str) -> Dict[str, Any]:
        """Get real-time statistics for a queue"""
        try:
            active_calls = CallSession.objects.filter(
                queue=queue_name,
                status__in=[CALL_STATUS['QUEUED'], CALL_STATUS['RINGING'], CALL_STATUS['CONNECTED']]
            ).count()
            
            available_agents = Agent.objects.filter(
                current_queue__name=queue_name,
                status=AGENT_STATUS['AVAILABLE'],
                is_active=True
            ).count()
            
            return {
                'queue': queue_name,
                'active_calls': active_calls,
                'available_agents': available_agents,
                'timestamp': timezone.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error getting queue real-time stats: {e}")
            return {}
    
    def get_processor_stats(self) -> Dict[str, Any]:
        """Get processor statistics"""
        return {
            'running': self.running,
            'processed_count': self.processed_count,
            'error_count': self.error_count,
            'active_sessions': len(self.active_sessions),
            'queue_log_path': str(self.queue_log_path),
            'last_file_position': self.last_file_position,
        }


class QueueStatsCalculator:
    """
    Calculates aggregated statistics for queues and agents
    """
    
    @staticmethod
    @timer_decorator
    async def calculate_queue_stats(queue_name: str, date: datetime = None):
        """Calculate statistics for a specific queue"""
        if date is None:
            date = timezone.now().date()
            
        try:
            # Get all calls for the day
            start_of_day = timezone.make_aware(datetime.combine(date, datetime.min.time()))
            end_of_day = timezone.make_aware(datetime.combine(date, datetime.max.time()))
            
            calls = await CallSession.objects.filter(
                queue=queue_name,
                start_time__range=(start_of_day, end_of_day)
            ).values()
            
            # Calculate hourly statistics
            for hour in range(24):
                hour_start = start_of_day.replace(hour=hour, minute=0, second=0, microsecond=0)
                hour_end = hour_start.replace(hour=hour+1) if hour < 23 else end_of_day
                
                hour_calls = [c for c in calls if hour_start <= c['start_time'] <= hour_end]
                
                stats = await QueueStatsCalculator._calculate_hourly_stats(hour_calls)
                
                # Save or update statistics
                queue = await Queue.objects.aget(name=queue_name)
                await QueueStats.objects.aupdate_or_create(
                    queue=queue,
                    date=date,
                    hour=hour,
                    defaults=stats
                )
                
            logger.info(f"Calculated queue stats for {queue_name} on {date}")
            
        except Exception as e:
            logger.error(f"Error calculating queue stats: {e}")
    
    @staticmethod
    async def _calculate_hourly_stats(calls: List[Dict]) -> Dict[str, Any]:
        """Calculate statistics for a specific hour"""
        if not calls:
            return {}
            
        total_calls = len(calls)
        answered_calls = len([c for c in calls if c['status'] == CALL_STATUS['COMPLETED']])
        abandoned_calls = len([c for c in calls if c['status'] == CALL_STATUS['ABANDONED']])
        failed_calls = len([c for c in calls if c['status'] in [CALL_STATUS['FAILED'], CALL_STATUS['MISSED']]])
        
        # Calculate durations
        talk_times = [c['duration'] for c in calls if c['duration'] > 0]
        wait_times = [c['wait_time'] for c in calls if c['wait_time'] > 0]
        
        total_talk_time = sum(talk_times)
        total_wait_time = sum(wait_times)
        avg_talk_time = int(total_talk_time / len(talk_times)) if talk_times else 0
        avg_wait_time = int(total_wait_time / len(wait_times)) if wait_times else 0
        
        # Calculate service level (calls answered within target time)
        service_level_target = 60  # 60 seconds default
        service_level_calls = len([c for c in calls if c['wait_time'] <= service_level_target and c['status'] == CALL_STATUS['COMPLETED']])
        service_level_achieved = (service_level_calls / answered_calls * 100) if answered_calls > 0 else 0
        
        return {
            'total_calls': total_calls,
            'answered_calls': answered_calls,
            'abandoned_calls': abandoned_calls,
            'failed_calls': failed_calls,
            'total_talk_time': total_talk_time,
            'total_wait_time': total_wait_time,
            'avg_talk_time': avg_talk_time,
            'avg_wait_time': avg_wait_time,
            'service_level_achieved': service_level_achieved,
            'service_level_target': 80.0,  # 80% default target
        }


# Global processor instance
queue_processor = QueueLogProcessor()