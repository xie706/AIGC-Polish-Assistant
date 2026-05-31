import versionMetadata from '../../version.json';

export const LOCAL_BUILD_VERSION = versionMetadata.display_version;
export const LOCAL_BUILD_LABEL = `Local v${LOCAL_BUILD_VERSION}`;
export const REPORT_PROCESS_PARALLELISM = 5;
export const REPORT_PROCESS_NOTE = `Report parallel x${REPORT_PROCESS_PARALLELISM}`;
