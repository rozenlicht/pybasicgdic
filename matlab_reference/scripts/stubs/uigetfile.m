function [FileName, PathName, FilterIndex] = uigetfile(varargin) %#ok<INUSD>
a = bgdic_queue('pop','uigetfile');
FileName = a{1};
PathName = a{2};
FilterIndex = 1;
end
