function src = original_dir()
% Folder holding the unmodified original MATLAB BasicGDIC program.
% Defaults to matlab_reference/original/; override with the BGDIC_SOURCE
% environment variable.
src = getenv('BGDIC_SOURCE');
if isempty(src)
    src = fullfile(fileparts(fileparts(mfilename('fullpath'))),'original');
end
end
