function varargout = selectarea(varargin)
% Scripted replacement: returns the queued control points (and curve).
a = bgdic_queue('pop','selectarea');
if iscell(a)
    varargout{1} = a{1};
    if numel(a) > 1
        varargout{2} = a{2};
    end
else
    varargout{1} = a;
    varargout{2} = a;
end
end
