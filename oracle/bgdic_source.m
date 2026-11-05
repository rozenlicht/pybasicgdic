function src = bgdic_source()
% Location of the read-only original BasicGDIC tree used as the oracle.
src = getenv('BGDIC_SOURCE');
if isempty(src)
    src = fullfile(fileparts(fileparts(mfilename('fullpath'))),'vendor','BasicGDIC-master');
end
end
