"""
API views for recordings
"""
import os
import logging
from django.http import FileResponse, Http404, HttpResponse
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser

from shared.decorators import require_permission, handle_exceptions
from shared.utils import OptimaxUtils

from .models import CallRecording, RecordingPlaybackSession, RecordingTranscription
from .manager import recording_manager, RecordingPlaybackManager, RecordingTranscriptionManager
from .services import RecordingService, RecordingExportService

logger = logging.getLogger(__name__)


class RecordingListView(APIView):
    """
    API view for listing recordings
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request):
        """Get list of recordings with filtering"""
        # Parse query parameters
        page = int(request.GET.get('page', 1))
        page_size = int(request.GET.get('page_size', 50))
        queue = request.GET.get('queue')
        agent = request.GET.get('agent')
        date_from = request.GET.get('date_from')
        date_to = request.GET.get('date_to')
        status_filter = request.GET.get('status', 'completed')
        
        try:
            recordings = await RecordingService.get_recordings(
                page=page,
                page_size=page_size,
                queue=queue,
                agent=agent,
                date_from=date_from,
                date_to=date_to,
                status=status_filter
            )
            
            return Response(recordings)
            
        except Exception as e:
            logger.error(f"Error getting recordings list: {e}")
            return Response(
                {'error': 'Failed to get recordings'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingDetailView(APIView):
    """
    API view for recording details
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, recording_id):
        """Get recording details"""
        try:
            recording = await recording_manager.get_recording(recording_id=recording_id)
            
            if not recording:
                return Response(
                    {'error': 'Recording not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Get transcription if available
            transcription = await RecordingTranscriptionManager.get_transcription(recording)
            
            recording_data = {
                'id': str(recording.id),
                'call_id': recording.call_id,
                'filename': recording.filename,
                'file_format': recording.file_format,
                'file_size': recording.file_size,
                'formatted_file_size': recording.formatted_file_size,
                'duration': recording.duration,
                'formatted_duration': recording.formatted_duration,
                'quality': recording.quality,
                'status': recording.status,
                'start_time': recording.start_time,
                'end_time': recording.end_time,
                'channels': recording.channels,
                'sample_rate': recording.sample_rate,
                'bit_rate': recording.bit_rate,
                'is_public': recording.is_public,
                'download_count': recording.download_count,
                'last_accessed': recording.last_accessed,
                'transcription_available': recording.transcription_available,
                'ai_analysis_available': recording.ai_analysis_available,
                'playback_url': recording.playback_url,
                'download_url': recording.download_url,
            }
            
            if transcription:
                recording_data['transcription'] = {
                    'status': transcription.status,
                    'word_count': transcription.word_count,
                    'confidence_score': transcription.confidence_score,
                    'language': transcription.language,
                    'engine': transcription.engine,
                }
            
            return Response(recording_data)
            
        except Exception as e:
            logger.error(f"Error getting recording details: {e}")
            return Response(
                {'error': 'Failed to get recording details'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingDownloadView(APIView):
    """
    API view for downloading recordings
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, recording_id):
        """Download recording file"""
        try:
            recording = await recording_manager.get_recording(recording_id=recording_id)
            
            if not recording:
                raise Http404("Recording not found")
            
            if not recording.file_exists:
                return Response(
                    {'error': 'Recording file not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Check permissions
            if not recording.is_public and not request.user.has_perm('recordings.download_recording'):
                return Response(
                    {'error': 'Permission denied'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Get file content
            file_content = await recording_manager.get_recording_file(recording)
            
            if not file_content:
                return Response(
                    {'error': 'Failed to read recording file'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            # Create response
            response = HttpResponse(file_content, content_type='audio/wav')
            response['Content-Disposition'] = f'attachment; filename="{recording.filename}"'
            response['Content-Length'] = len(file_content)
            
            # Update download count
            recording.download_count += 1
            recording.last_accessed = timezone.now()
            await recording.asave()
            
            logger.info(f"Recording {recording.call_id} downloaded by user {request.user}")
            
            return response
            
        except Http404:
            raise
        except Exception as e:
            logger.error(f"Error downloading recording: {e}")
            return Response(
                {'error': 'Failed to download recording'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingPlaybackView(APIView):
    """
    API view for recording playback
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, recording_id):
        """Get recording playback URL and information"""
        try:
            recording = await recording_manager.get_recording(recording_id=recording_id)
            
            if not recording:
                return Response(
                    {'error': 'Recording not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            if not recording.file_exists:
                return Response(
                    {'error': 'Recording file not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Create playback session
            user_agent = request.META.get('HTTP_USER_AGENT', '')
            ip_address = OptimaxUtils.get_client_ip(request)
            
            playback_session = await RecordingPlaybackManager.create_playback_session(
                recording=recording,
                user=request.user,
                user_agent=user_agent,
                ip_address=ip_address
            )
            
            playback_data = {
                'recording_id': str(recording.id),
                'call_id': recording.call_id,
                'session_id': playback_session.session_id if playback_session else None,
                'playback_url': recording.playback_url,
                'duration': recording.duration,
                'formatted_duration': recording.formatted_duration,
                'file_format': recording.file_format,
                'file_size': recording.file_size,
                'formatted_file_size': recording.formatted_file_size,
            }
            
            return Response(playback_data)
            
        except Exception as e:
            logger.error(f"Error setting up recording playback: {e}")
            return Response(
                {'error': 'Failed to setup recording playback'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingUploadView(APIView):
    """
    API view for uploading recordings
    """
    parser_classes = [MultiPartParser, FormParser]
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Upload recording file"""
        try:
            if 'file' not in request.FILES:
                return Response(
                    {'error': 'No file provided'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            file = request.FILES['file']
            call_id = request.data.get('call_id')
            file_format = request.data.get('file_format', 'wav')
            start_time = request.data.get('start_time')
            
            if not call_id:
                return Response(
                    {'error': 'Call ID is required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Parse start time
            if start_time:
                try:
                    start_time = timezone.datetime.fromisoformat(start_time)
                except ValueError:
                    return Response(
                        {'error': 'Invalid start time format'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            
            # Create recording entry
            recording = await recording_manager.create_recording(
                call_id=call_id,
                filename=file.name,
                file_format=file_format,
                start_time=start_time
            )
            
            if not recording:
                return Response(
                    {'error': 'Failed to create recording entry'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            # Save file
            success = await recording_manager.save_recording_file(recording, file.read())
            
            if not success:
                return Response(
                    {'error': 'Failed to save recording file'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            return Response({
                'recording_id': str(recording.id),
                'call_id': recording.call_id,
                'filename': recording.filename,
                'file_path': recording.file_path,
                'file_size': recording.file_size,
                'duration': recording.duration,
                'message': 'Recording uploaded successfully'
            }, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Error uploading recording: {e}")
            return Response(
                {'error': 'Failed to upload recording'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingDeleteView(APIView):
    """
    API view for deleting recordings
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def delete(self, request, recording_id):
        """Delete recording"""
        try:
            recording = await recording_manager.get_recording(recording_id=recording_id)
            
            if not recording:
                return Response(
                    {'error': 'Recording not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            permanent = request.data.get('permanent', False)
            
            success = await recording_manager.delete_recording(recording, permanent)
            
            if not success:
                return Response(
                    {'error': 'Failed to delete recording'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            action = "permanently deleted" if permanent else "soft deleted"
            return Response({
                'message': f'Recording {action} successfully'
            })
            
        except Exception as e:
            logger.error(f"Error deleting recording: {e}")
            return Response(
                {'error': 'Failed to delete recording'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingTranscriptionView(APIView):
    """
    API view for recording transcriptions
    """
    
    @require_permission('agent')
    @handle_exceptions
    async def get(self, request, recording_id):
        """Get recording transcription"""
        try:
            recording = await recording_manager.get_recording(recording_id=recording_id)
            
            if not recording:
                return Response(
                    {'error': 'Recording not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            transcription = await RecordingTranscriptionManager.get_transcription(recording)
            
            if not transcription:
                return Response(
                    {'error': 'Transcription not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            transcription_data = {
                'recording_id': str(recording.id),
                'call_id': recording.call_id,
                'status': transcription.status,
                'transcription_text': transcription.transcription_text,
                'word_count': transcription.word_count,
                'confidence_score': transcription.confidence_score,
                'language': transcription.language,
                'engine': transcription.engine,
                'processing_time': transcription.processing_time,
                'created_at': transcription.created_at,
                'updated_at': transcription.updated_at,
            }
            
            return Response(transcription_data)
            
        except Exception as e:
            logger.error(f"Error getting transcription: {e}")
            return Response(
                {'error': 'Failed to get transcription'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @require_permission('supervisor')
    @handle_exceptions
    async def post(self, request, recording_id):
        """Request transcription for recording"""
        try:
            recording = await recording_manager.get_recording(recording_id=recording_id)
            
            if not recording:
                return Response(
                    {'error': 'Recording not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            engine = request.data.get('engine', 'whisper')
            language = request.data.get('language', 'en')
            
            transcription = await RecordingTranscriptionManager.create_transcription_job(
                recording=recording,
                engine=engine,
                language=language
            )
            
            if not transcription:
                return Response(
                    {'error': 'Failed to create transcription job'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            return Response({
                'transcription_id': str(transcription.id),
                'status': transcription.status,
                'engine': transcription.engine,
                'language': transcription.language,
                'message': 'Transcription job created successfully'
            }, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Error creating transcription job: {e}")
            return Response(
                {'error': 'Failed to create transcription job'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingStorageView(APIView):
    """
    API view for recording storage information
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def get(self, request):
        """Get recording storage usage"""
        try:
            storage_usage = await recording_manager.get_storage_usage()
            
            return Response(storage_usage)
            
        except Exception as e:
            logger.error(f"Error getting storage usage: {e}")
            return Response(
                {'error': 'Failed to get storage usage'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingExportView(APIView):
    """
    API view for recording exports
    """
    
    @require_permission('supervisor')
    @handle_exceptions
    async def post(self, request):
        """Create recording export job"""
        try:
            export_config = {
                'user': request.user,
                'export_format': request.data.get('format', 'zip'),
                'include_recordings': request.data.get('include_recordings', True),
                'include_transcriptions': request.data.get('include_transcriptions', False),
                'include_analysis': request.data.get('include_analysis', False),
                'date_range_start': request.data.get('date_range_start'),
                'date_range_end': request.data.get('date_range_end'),
                'queues': request.data.get('queues', []),
                'agents': request.data.get('agents', []),
            }
            
            export_job = await RecordingExportService.create_export_job(export_config)
            
            if not export_job:
                return Response(
                    {'error': 'Failed to create export job'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            return Response({
                'job_id': export_job.job_id,
                'status': export_job.status,
                'message': 'Export job created successfully'
            }, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Error creating export job: {e}")
            return Response(
                {'error': 'Failed to create export job'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @require_permission('supervisor')
    @handle_exceptions
    async def get(self, request, job_id):
        """Get export job status"""
        try:
            export_job = await RecordingExportService.get_export_job(job_id)
            
            if not export_job:
                return Response(
                    {'error': 'Export job not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            job_data = {
                'job_id': export_job.job_id,
                'status': export_job.status,
                'progress': export_job.progress,
                'total_items': export_job.total_items,
                'processed_items': export_job.processed_items,
                'output_filename': export_job.output_filename,
                'file_size': export_job.file_size,
                'formatted_file_size': export_job.formatted_file_size,
                'download_url': export_job.download_url,
                'created_at': export_job.created_at,
                'completed_at': export_job.completed_at,
            }
            
            return Response(job_data)
            
        except Exception as e:
            logger.error(f"Error getting export job status: {e}")
            return Response(
                {'error': 'Failed to get export job status'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class RecordingCleanupView(APIView):
    """
    API view for recording cleanup
    """
    
    @require_permission('administrator')
    @handle_exceptions
    async def post(self, request):
        """Clean up old recordings"""
        try:
            days = int(request.data.get('days', 90))
            dry_run = request.data.get('dry_run', True)
            
            cleanup_stats = await RecordingExportService.cleanup_old_recordings(days, dry_run)
            
            action = "simulated" if dry_run else "executed"
            cleanup_stats['message'] = f'Recording cleanup {action} successfully'
            cleanup_stats['dry_run'] = dry_run
            
            return Response(cleanup_stats)
            
        except Exception as e:
            logger.error(f"Error cleaning up recordings: {e}")
            return Response(
                {'error': 'Failed to cleanup recordings'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )