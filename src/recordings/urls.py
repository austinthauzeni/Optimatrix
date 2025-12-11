"""
URL configuration for recordings
"""
from django.urls import path
from . import api

app_name = 'recordings'

urlpatterns = [
    # Recording management
    path('', api.RecordingListView.as_view(), name='recording_list'),
    path('upload/', api.RecordingUploadView.as_view(), name='recording_upload'),
    path('<uuid:recording_id>/', api.RecordingDetailView.as_view(), name='recording_detail'),
    path('<uuid:recording_id>/download/', api.RecordingDownloadView.as_view(), name='recording_download'),
    path('<uuid:recording_id>/play/', api.RecordingPlaybackView.as_view(), name='recording_play'),
    path('<uuid:recording_id>/delete/', api.RecordingDeleteView.as_view(), name='recording_delete'),
    
    # Transcription
    path('<uuid:recording_id>/transcription/', api.RecordingTranscriptionView.as_view(), name='recording_transcription'),
    
    # Storage
    path('storage/usage/', api.RecordingStorageView.as_view(), name='storage_usage'),
    
    # Export
    path('export/', api.RecordingExportView.as_view(), name='recording_export'),
    path('export/<str:job_id>/', api.RecordingExportView.as_view(), name='export_status'),
    
    # Cleanup
    path('cleanup/', api.RecordingCleanupView.as_view(), name='recording_cleanup'),
]