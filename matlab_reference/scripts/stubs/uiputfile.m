function [FileName, PathName, FilterIndex] = uiputfile(varargin) %#ok<INUSD>
a = bgdic_queue('pop','uiputfile');
FileName = a{1};
PathName = a{2};
FilterIndex = 1;
end
